"""Actual engagement reconstruction over overlapping tracking segments."""
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import MemoryNode, MemorySession
from app.domains.events.models import DomainEvent


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _clip(start: datetime, end: datetime, left: datetime, right: datetime):
    start, end = max(_utc(start), left), min(_utc(end), right)
    return (start, end) if end > start else None


def _union(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    result = []
    for start, end in sorted(intervals):
        if not result or start > result[-1][1]:
            result.append([start, end])
        else:
            result[-1][1] = max(result[-1][1], end)
    return [(a, b) for a, b in result]


def _unassigned_gaps(intervals: list[tuple[datetime, datetime]], tracking_started_at: datetime | None,
                     start: datetime, end: datetime):
    """Unknown tracking boundary means unknown unassigned time, not range start."""
    if tracking_started_at is None:
        return []
    boundary = max(start, _utc(tracking_started_at))
    return _complement(intervals, boundary, end) if end > boundary else []


def _complement(intervals: list[tuple[datetime, datetime]], start: datetime, end: datetime):
    cursor, gaps = start, []
    for left, right in _union(intervals):
        if left > cursor:
            gaps.append((cursor, left))
        cursor = max(cursor, right)
    if cursor < end:
        gaps.append((cursor, end))
    return gaps


async def reconstruct_actual_timeline(db: AsyncSession, owner_id: str, from_at: datetime,
                                      to_at: datetime, as_of: datetime | None = None,
                                      timezone_name: str = "UTC") -> dict:
    # Tracking is an independently developed domain. Import its authoritative
    # persistence models only when reconstructing actual intervals so this module
    # remains importable in the events/timeline workstream before tracking lands.
    from app.domains.tracking.models import (
        TrackingCorrection, TrackingSegment, TrackingSessionState, UserTrackingState,
    )

    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        display_zone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        raise ValueError("timezone must be a valid IANA timezone") from None

    left, right = _utc(from_at), _utc(to_at)
    if right <= left:
        raise ValueError("to must be later than from")
    as_of = _utc(as_of or datetime.now(timezone.utc))
    effective_right = min(right, as_of)
    if effective_right <= left:
        effective_right = left
    segments = list(await db.scalars(select(TrackingSegment).where(
        TrackingSegment.owner_id == owner_id, TrackingSegment.started_at < effective_right,
        (TrackingSegment.ended_at.is_(None)) | (TrackingSegment.ended_at > left),
    ).order_by(TrackingSegment.started_at, TrackingSegment.id)))
    corrections = list(await db.scalars(select(TrackingCorrection).where(
        TrackingCorrection.owner_id == owner_id,
        TrackingCorrection.corrected_at <= as_of,
    ).order_by(TrackingCorrection.corrected_at.desc())))
    latest = {}
    for correction in corrections:
        latest.setdefault(correction.session_id, correction)
    if latest:
        segments = [segment for segment in segments if segment.session_id not in latest]
        for session_id, correction in latest.items():
            for index, item in enumerate(correction.segments_json):
                segments.append(type("CorrectedSegment", (), {
                    "id": f"correction:{correction.id}:{index}", "session_id": session_id,
                    "mode": item["mode"], "started_at": datetime.fromisoformat(item["startedAt"]),
                    "ended_at": datetime.fromisoformat(item["endedAt"]),
                })())
    session_ids = {segment.session_id for segment in segments} | set(latest)
    sessions = list(await db.scalars(select(MemorySession).where(
        MemorySession.owner_id == owner_id, MemorySession.id.in_(session_ids or {""})
    )))
    session_map = {item.id: item for item in sessions}
    node_ids = {item.node_id for item in sessions if item.node_id}
    nodes = list(await db.scalars(select(MemoryNode).where(
        MemoryNode.owner_id == owner_id, MemoryNode.id.in_(node_ids or {""})
    )))
    node_map = {item.id: item for item in nodes}
    from app.models import MemoryRelationship
    edges = list(await db.execute(select(MemoryRelationship.relationship_type,
        MemoryRelationship.source_node_id, MemoryRelationship.target_node_id).where(
        MemoryRelationship.owner_id == owner_id,
        MemoryRelationship.relationship_type.in_(["part of", "contains"]))))
    parent_map = {}
    for relationship_type, source_id, target_id in edges:
        child, parent = (source_id, target_id) if relationship_type == "part of" else (target_id, source_id)
        parent_map[child] = parent
    ancestor_ids, frontier = set(), list(node_ids)
    while frontier:
        parent_id = parent_map.get(frontier.pop())
        if parent_id and parent_id not in ancestor_ids:
            ancestor_ids.add(parent_id)
            frontier.append(parent_id)
    missing_ancestors = ancestor_ids - set(node_map)
    if missing_ancestors:
        ancestors = await db.scalars(select(MemoryNode).where(
            MemoryNode.owner_id == owner_id, MemoryNode.id.in_(missing_ancestors)))
        node_map.update({item.id: item for item in ancestors})
    def breadcrumb(node_id):
        path, seen, current = [], set(), node_id
        while current and current not in seen and current in node_map:
            seen.add(current)
            node = node_map[current]
            path.append({"id": node.id, "type": node.node_type, "title": node.title})
            current = parent_map.get(current)
        return list(reversed(path))
    intervals, assigned = [], []
    for segment in segments:
        raw_end = segment.ended_at or as_of
        clipped = _clip(segment.started_at, raw_end, left, effective_right)
        if not clipped:
            continue
        session = session_map.get(segment.session_id)
        # Null-node sessions are not a second timer for Unassigned. Their elapsed
        # time is represented once by the derived unassigned complement below.
        if session is None or session.node_id is None:
            continue
        node = node_map.get(session.node_id)
        intervals.append({
            "id": segment.id, "sessionId": segment.session_id, "nodeId": session.node_id,
            "title": node.title if node else session.title,
            "nodeType": node.node_type if node else None,
            "breadcrumb": breadcrumb(node.id) if node else [], "mode": segment.mode,
            "start": clipped[0].isoformat().replace("+00:00", "Z"),
            "end": clipped[1].isoformat().replace("+00:00", "Z"),
            "originalStart": _utc(segment.started_at).isoformat().replace("+00:00", "Z"),
            "originalEnd": _utc(raw_end).isoformat().replace("+00:00", "Z"),
            "isOpen": segment.ended_at is None,
        })
        assigned.append(clipped)
    state = await db.get(UserTrackingState, owner_id)
    tracking_boundary = state.tracking_started_at if state else None
    gaps = _unassigned_gaps(assigned, tracking_boundary, left, effective_right)
    domain_events = list(await db.scalars(select(DomainEvent).where(
        DomainEvent.owner_id == owner_id, DomainEvent.occurred_at >= left,
        DomainEvent.occurred_at < right,
    ).order_by(DomainEvent.occurred_at, DomainEvent.id)))
    events = [{
        "id": event.id,
        "eventType": event.event_type,
        "entityType": event.entity_type,
        "entityId": event.entity_id,
        "nodeId": event.node_id,
        "sessionId": event.session_id,
        "occurredAt": _utc(event.occurred_at).isoformat().replace("+00:00", "Z"),
        "recordedAt": _utc(event.recorded_at).isoformat().replace("+00:00", "Z"),
        "metadata": event.metadata_json or {},
    } for event in domain_events]
    events.sort(key=lambda e: (e["occurredAt"], e["id"]))
    # A gap between consecutive segments of one session is a paused interval:
    # mode changes are adjacent segments at the same authoritative transition time.
    by_session = {}
    for segment in segments:
        by_session.setdefault(segment.session_id, []).append(segment)
    projections = list(await db.scalars(select(TrackingSessionState).where(
        TrackingSessionState.owner_id == owner_id,
        TrackingSessionState.session_id.in_(session_ids or {""}),
    )))
    projection_map = {item.session_id: item for item in projections}
    pauses = []
    for session_id, history in by_session.items():
        history.sort(key=lambda item: _utc(item.started_at))
        for previous, following in zip(history, history[1:]):
            pause_start = _utc(previous.ended_at) if previous.ended_at else None
            pause_end = _utc(following.started_at)
            if pause_start and pause_end > pause_start:
                clipped_pause = _clip(pause_start, pause_end, left, effective_right)
                if clipped_pause:
                    pauses.append({"sessionId": session_id,
                        "start": clipped_pause[0].isoformat().replace("+00:00", "Z"),
                        "end": clipped_pause[1].isoformat().replace("+00:00", "Z"), "kind": "paused"})
        projection = projection_map.get(session_id)
        if history and projection and projection.status == "paused":
            last_end = history[-1].ended_at
            if last_end:
                clipped_pause = _clip(last_end, as_of, left, effective_right)
                if clipped_pause:
                    pauses.append({"sessionId": session_id,
                        "start": clipped_pause[0].isoformat().replace("+00:00", "Z"),
                        "end": clipped_pause[1].isoformat().replace("+00:00", "Z"),
                        "kind": "paused", "isOpen": True})
    return {
        "from": left.isoformat().replace("+00:00", "Z"),
        "to": right.isoformat().replace("+00:00", "Z"),
        "asOf": as_of.isoformat().replace("+00:00", "Z"),
        "timezone": display_zone.key,
        "intervals": sorted(intervals, key=lambda x: (x["start"], x["id"])),
        "pausedIntervals": sorted(pauses, key=lambda x: (x["start"], x["sessionId"])),
        "unassignedIntervals": [{"start": a.isoformat().replace("+00:00", "Z"),
            "end": b.isoformat().replace("+00:00", "Z")} for a, b in gaps],
        "events": events,
    }
