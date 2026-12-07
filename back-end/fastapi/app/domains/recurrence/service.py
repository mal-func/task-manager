"""Pure recurrence calendar arithmetic and idempotent occurrence materialization."""
from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.recurrence.models import RecurrenceRule, TaskOccurrence


def occurrence_dates(rule: RecurrenceRule, start: date, end: date):
    """Yield local calendar dates matching a rule, inclusively."""
    first = max(start, rule.start_date)
    last = min(end, rule.end_date) if rule.end_date else end
    if last < first:
        return
    weekdays = set(rule.by_weekday or [rule.start_date.weekday()])
    cursor = first
    while cursor <= last:
        day_delta = (cursor - rule.start_date).days
        if rule.frequency == "daily":
            matches = day_delta >= 0 and day_delta % rule.interval == 0
        elif rule.frequency in {"weekly", "custom"}:
            week_delta = day_delta // 7
            matches = day_delta >= 0 and week_delta % rule.interval == 0 and cursor.weekday() in weekdays
        elif rule.frequency == "monthly":
            month_delta = (cursor.year - rule.start_date.year) * 12 + cursor.month - rule.start_date.month
            month_day = min(rule.start_date.day, monthrange(cursor.year, cursor.month)[1])
            matches = month_delta >= 0 and month_delta % rule.interval == 0 and cursor.day == month_day
        else:
            matches = False
        if matches:
            # maxOccurrences counts the rule's sequence from startDate, not the requested page.
            if rule.max_occurrences is None or sequence_index(rule, cursor) < rule.max_occurrences:
                yield cursor
        cursor += timedelta(days=1)


def sequence_index(rule: RecurrenceRule, candidate: date) -> int:
    """Zero-based index of a matching candidate in its rule sequence."""
    start = rule.start_date
    if candidate < start:
        return 0
    if rule.frequency == "daily":
        return (candidate - start).days // rule.interval
    if rule.frequency in {"weekly", "custom"}:
        weekdays = sorted(set(rule.by_weekday or [start.weekday()]))
        week_number = (candidate - start).days // 7
        active_week = week_number // rule.interval
        before = sum(1 for offset in range(7) if start + timedelta(days=offset) < candidate and (start + timedelta(days=offset)).weekday() in weekdays)
        # Count complete active weeks plus matching weekdays before this candidate.
        count = 0
        cursor = start
        while cursor < candidate:
            week = (cursor - start).days // 7
            if week % rule.interval == 0 and cursor.weekday() in weekdays:
                count += 1
            cursor += timedelta(days=1)
        return count
    if rule.frequency == "monthly":
        months = (candidate.year - start.year) * 12 + candidate.month - start.month
        return max(0, months // rule.interval)
    return 0


def local_wall_time(day: date, wall_time: time, timezone_name: str) -> datetime:
    """Resolve a local wall time; choose earlier fold and shift gaps forward."""
    zone = ZoneInfo(timezone_name)
    naive = datetime.combine(day, wall_time.replace(tzinfo=None))
    candidate = naive.replace(tzinfo=zone, fold=0)
    round_trip = candidate.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
    if round_trip == naive:
        return candidate.astimezone(timezone.utc)
    # Nonexistent spring-forward wall times are moved forward to the first valid minute.
    for minutes in range(1, 181):
        shifted = naive + timedelta(minutes=minutes)
        candidate = shifted.replace(tzinfo=zone, fold=0)
        if candidate.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) == shifted:
            return candidate.astimezone(timezone.utc)
    raise ValueError(f"Could not resolve local time {naive} in {timezone_name}")


async def materialize_occurrences(
    db: AsyncSession,
    rule: RecurrenceRule,
    start: date,
    end: date,
) -> list[TaskOccurrence]:
    """Insert missing rule/date rows; unique occurrence keys make retries safe."""
    existing = await db.scalars(select(TaskOccurrence).where(
        TaskOccurrence.owner_id == rule.owner_id,
        TaskOccurrence.recurrence_rule_id == rule.id,
    ))
    keys = {item.occurrence_key for item in existing}
    created: list[TaskOccurrence] = []
    for day in occurrence_dates(rule, start, end):
        key = day.isoformat() if rule.local_time is None else f"{day.isoformat()}T{rule.local_time.isoformat(timespec='minutes')}"
        if key in keys:
            continue
        start_at = local_wall_time(day, rule.local_time, rule.timezone) if rule.local_time else None
        end_at = start_at + timedelta(seconds=rule.duration_seconds) if start_at and rule.duration_seconds else None
        item = TaskOccurrence(
            owner_id=rule.owner_id,
            recurrence_rule_id=rule.id,
            node_id=rule.node_id,
            occurrence_key=key,
            scheduled_date=day,
            scheduled_start_at=start_at,
            scheduled_end_at=end_at,
            status="pending",
        )
        db.add(item)
        created.append(item)
        keys.add(key)
    return created


def mark_overdue(occurrence: TaskOccurrence, now: datetime) -> None:
    if occurrence.status != "pending":
        return
    due = occurrence.scheduled_start_at
    if due is None and occurrence.scheduled_date is not None:
        due = datetime.combine(occurrence.scheduled_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
    if due is not None:
        if due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        if due <= now:
            occurrence.status = "overdue"
