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
    delta = (candidate - rule.start_date).days
    week_index, day_index = divmod(delta, 7)
    complete_active_weeks = (week_index + rule.interval - 1) // rule.interval
    count = complete_active_weeks * len(weekdays)
    if week_index % rule.interval == 0:
        count += sum(
            1 for offset in range(day_index)
            if (rule.start_date.weekday() + offset) % 7 in weekdays
        )
    return count
