"""Chronological event collection for a node and its primary descendants."""
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.domains.events.models import DomainEvent
from app.domains.tracking.models import TrackingEvent, TrackingSegment, TrackingCorrection
from app.models import MemoryNode, MemorySession
from .planning_timeline import descendant_ids


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


async def reconstruct_contextual_timeline(db: AsyncSession, owner_id: str, node_id: str,
                                          from_at: datetime | None = None,
                                          to_at: datetime | None = None) -> dict:
    node_ids = await descendant_ids(db, owner_id, node_id)
    query = select(DomainEvent).where(DomainEvent.owner_id == owner_id,
        ((DomainEvent.node_id.in_(node_ids)) | ((DomainEvent.entity_type == "node") & (DomainEvent.entity_id.in_(node_ids)))))
    if from_at:
        query = query.where(DomainEvent.occurred_at >= _utc(from_at))
    if to_at:
        query = query.where(DomainEvent.occurred_at < _utc(to_at))
    events = list(await db.scalars(query))
    sessions = list(await db.scalars(select(MemorySession).where(
        MemorySession.owner_id == owner_id, MemorySession.node_id.in_(node_ids)
    )))
    session_ids = {session.id for session in sessions}
    tracking_events = list(await db.scalars(select(TrackingEvent).where(
        TrackingEvent.owner_id == owner_id, TrackingEvent.session_id.in_(session_ids or {""})
    )))
    if from_at:
        tracking_events = [event for event in tracking_events if _utc(event.occurred_at) >= _utc(from_at)]
    if to_at:
        tracking_events = [event for event in tracking_events if _utc(event.occurred_at) < _utc(to_at)]
    result = [{"id": event.id, "eventType": event.event_type, "entityType": event.entity_type,
        "entityId": event.entity_id, "nodeId": event.node_id, "sessionId": event.session_id,
        "occurredAt": _utc(event.occurred_at).isoformat().replace("+00:00", "Z"),
        "recordedAt": _utc(event.recorded_at).isoformat().replace("+00:00", "Z"),
        "metadata": event.metadata_json or {}} for event in events]
    result.extend({"id": event.id, "eventType": event.event_type, "entityType": event.entity_type,
        "entityId": event.entity_id, "nodeId": next((s.node_id for s in sessions if s.id == event.session_id), None),
        "sessionId": event.session_id, "occurredAt": _utc(event.occurred_at).isoformat().replace("+00:00", "Z"),
        "recordedAt": _utc(event.recorded_at).isoformat().replace("+00:00", "Z"),
        "metadata": event.metadata_json or {}} for event in tracking_events)
    result.sort(key=lambda item: (item["occurredAt"], item["id"]))
    return {"nodeId": node_id, "descendantNodeIds": sorted(node_ids), "events": result,
        "range": {"from": _utc(from_at).isoformat() if from_at else None,
                  "to": _utc(to_at).isoformat() if to_at else None}}
