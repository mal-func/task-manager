"""Recurrence calendar arithmetic, timezone resolution, and occurrence lifecycle."""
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
            # Week intervals are anchored to the Monday of startDate's calendar week.
            week_start = rule.start_date - timedelta(days=rule.start_date.weekday())
            week_delta = (cursor - week_start).days // 7
            matches = day_delta >= 0 and week_delta % rule.interval == 0 and cursor.weekday() in weekdays
        elif rule.frequency == "monthly":
            month_delta = (cursor.year - rule.start_date.year) * 12 + cursor.month - rule.start_date.month
            month_day = min(rule.start_date.day, monthrange(cursor.year, cursor.month)[1])
            matches = month_delta >= 0 and month_delta % rule.interval == 0 and cursor.day == month_day
        else:
            matches = False
        if matches and (rule.max_occurrences is None or sequence_index(rule, cursor) < rule.max_occurrences):
            yield cursor
        cursor += timedelta(days=1)


def occurrence_key_for(rule: RecurrenceRule, day: date) -> str:
    local_time = time.fromisoformat(rule.local_time).isoformat(timespec="seconds") if rule.local_time else "date"
    return f"{day.isoformat()}T{local_time}[{rule.timezone}]"


def sequence_index(rule: RecurrenceRule, candidate: date) -> int:
    """Zero-based index of a matching candidate in its rule sequence."""
    if candidate <= rule.start_date:
        return 0
    if rule.frequency == "daily":
        return (candidate - rule.start_date).days // rule.interval
    if rule.frequency == "monthly":
        months = (candidate.year - rule.start_date.year) * 12 + candidate.month - rule.start_date.month
        return max(0, months // rule.interval)
    weekdays = set(rule.by_weekday or [rule.start_date.weekday()])
    week_start = rule.start_date - timedelta(days=rule.start_date.weekday())
    week_index = (candidate - week_start).days // 7
    # Count all matching weekdays in completed active weeks, then those before
    # candidate in its current active week. The first week is clipped at startDate.
    completed_active_weeks = (week_index + rule.interval - 1) // rule.interval
    if completed_active_weeks:
        first_week_count = sum(1 for weekday in weekdays if weekday >= rule.start_date.weekday())
        count = first_week_count + (completed_active_weeks - 1) * len(weekdays)
    else:
        count = 0
    if week_index % rule.interval == 0:
        lower_bound = rule.start_date.weekday() if week_index == 0 else 0
        count += sum(1 for weekday in weekdays if lower_bound <= weekday < candidate.weekday())
    return count


def local_wall_time(day: date, wall_time: time, timezone_name: str) -> datetime:
    """Resolve a local wall time; choose earlier fold and shift gaps forward."""
    zone = ZoneInfo(timezone_name)
    naive = datetime.combine(day, wall_time.replace(tzinfo=None))
    candidate = naive.replace(tzinfo=zone, fold=0)
    round_trip = candidate.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
    if round_trip == naive:
        return candidate.astimezone(timezone.utc)
    # Nonexistent spring-forward wall times move forward to the first valid minute.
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
        key = occurrence_key_for(rule, day)
        if key in keys:
            continue
        start_at = local_wall_time(day, time.fromisoformat(rule.local_time), rule.timezone) if rule.local_time else None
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


def mark_overdue(occurrence: TaskOccurrence, now: datetime, timezone_name: str) -> None:
    """Mark a pending occurrence overdue at its scheduled start or local day end."""
    if occurrence.status != "pending":
        return
    if occurrence.scheduled_start_at is not None:
        due = occurrence.scheduled_start_at
        if due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        is_due = due <= now
    elif occurrence.scheduled_date is not None:
        is_due = now.astimezone(ZoneInfo(timezone_name)).date() > occurrence.scheduled_date
    else:
        is_due = False
    if is_due:
        occurrence.status = "overdue"


def transition_occurrence_status(occurrence: TaskOccurrence, status: str, now: datetime) -> None:
    """Apply a user action without allowing terminal occurrences to be reopened."""
    if occurrence.status in {"completed", "skipped", "dismissed", "rescheduled"}:
        if status != occurrence.status:
            raise ValueError("A closed occurrence cannot change state")
        return
    if status not in {"in_progress", "completed", "skipped", "dismissed"}:
        raise ValueError("Unsupported occurrence transition")
    occurrence.status = status
    occurrence.completed_at = now if status == "completed" else None
    occurrence.updated_at = now


def make_rescheduled_occurrence(occurrence: TaskOccurrence, **changes) -> TaskOccurrence:
    """Create a replacement occurrence while retaining the original as history."""
    if occurrence.status in {"completed", "skipped", "dismissed", "rescheduled"}:
        raise ValueError("This occurrence can no longer be rescheduled")
    replacement = TaskOccurrence(
        owner_id=occurrence.owner_id,
        recurrence_rule_id=occurrence.recurrence_rule_id,
        node_id=occurrence.node_id,
        schedule_id=occurrence.schedule_id,
        occurrence_key=f"rescheduled:{occurrence.id}",
        scheduled_date=changes.get("scheduled_date", occurrence.scheduled_date),
        scheduled_start_at=changes.get("scheduled_start_at", occurrence.scheduled_start_at),
        scheduled_end_at=changes.get("scheduled_end_at", occurrence.scheduled_end_at),
        deadline_at=changes.get("deadline_at", occurrence.deadline_at),
        status="pending",
        rescheduled_from_occurrence_id=occurrence.id,
    )
    occurrence.status = "rescheduled"
    return replacement
