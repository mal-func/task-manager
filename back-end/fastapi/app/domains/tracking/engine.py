from datetime import datetime, timezone
from collections.abc import Iterable

ACTIVE_MODES = {"focus", "background"}
STATUSES = ACTIVE_MODES | {"paused", "completed"}
TRANSITIONS = {
    "pause": ACTIVE_MODES,
    "resume": {"paused"},
    "set-mode": ACTIVE_MODES,
    "complete": ACTIVE_MODES | {"paused"},
    "stop": ACTIVE_MODES | {"paused"},
}

def utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

def seconds(start: datetime, end: datetime) -> int:
    return max(0, int((utc(end) - utc(start)).total_seconds()))

def validate_transition(current: str, action: str, target_mode: str | None = None) -> str:
    if current not in STATUSES or action not in TRANSITIONS or current not in TRANSITIONS[action]:
        raise ValueError(f"Cannot {action} a {current} session.")
    if action == "resume":
        if target_mode not in ACTIVE_MODES:
            raise ValueError("Resuming requires focus or background mode.")
        return target_mode
    if action == "set-mode":
        if target_mode not in ACTIVE_MODES:
            raise ValueError("Mode must be focus or background.")
        if target_mode == current:
            raise ValueError("Session is already in that mode.")
        return target_mode
    return {"pause": "paused", "complete": "completed", "stop": "completed"}[action]

def merge_intervals(intervals: Iterable[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    ordered = sorted((utc(a), utc(b)) for a, b in intervals if utc(b) > utc(a))
    merged: list[list[datetime]] = []
    for start, end in ordered:
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        elif end > merged[-1][1]:
            merged[-1][1] = end
    return [(a, b) for a, b in merged]

def interval_seconds(intervals: Iterable[tuple[datetime, datetime]]) -> int:
    return sum(seconds(a, b) for a, b in merge_intervals(intervals))

def duration_metrics(segments, start: datetime, end: datetime, tracking_started_at: datetime | None = None) -> dict[str, int]:
    start, end = utc(start), utc(end)
    focus, background, all_intervals = [], [], []
    for segment in segments:
        left = max(start, utc(segment.started_at))
        right = min(end, utc(segment.ended_at) if segment.ended_at else end)
        if right <= left:
            continue
        interval = (left, right)
        all_intervals.append(interval)
        (focus if segment.mode == "focus" else background).append(interval)
    boundary = max(start, utc(tracking_started_at)) if tracking_started_at else start
    unassigned = interval_seconds([(boundary, end)]) - interval_seconds(
        [(max(boundary, a), b) for a, b in merge_intervals(all_intervals) if b > boundary]
    ) if end > boundary else 0
    return {
        "focusSeconds": sum(seconds(a, b) for a, b in focus),
        "backgroundSeconds": sum(seconds(a, b) for a, b in background),
        "grossTrackedSeconds": sum(seconds(a, b) for a, b in all_intervals),
        "uniqueElapsedSeconds": interval_seconds(all_intervals),
        "unassignedSeconds": max(0, unassigned),
    }

def unassigned_intervals(segments, start: datetime, end: datetime,
                         tracking_started_at: datetime | None = None) -> list[tuple[datetime, datetime]]:
    """Return uncovered wall-clock intervals after the user's tracking boundary."""
    start, end = utc(start), utc(end)
    boundary = max(start, utc(tracking_started_at)) if tracking_started_at else start
    if end <= boundary:
        return []
    assigned = merge_intervals(
        (max(boundary, utc(item.started_at)),
         min(end, utc(item.ended_at) if item.ended_at else end))
        for item in segments
        if (utc(item.ended_at) if item.ended_at else end) > boundary
        and utc(item.started_at) < end
    )
    result = []
    cursor = boundary
    for left, right in assigned:
        if left > cursor:
            result.append((cursor, left))
        cursor = max(cursor, right)
    if cursor < end:
        result.append((cursor, end))
    return result
