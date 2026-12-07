"""Read/query contracts for the canonical log and legacy tracking event adapter."""
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.domains.tracking.models import TrackingEvent
from .models import DomainEvent
from .repository import list_events


def _as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _tracking_data(event: TrackingEvent) -> dict:
    return {"id": event.id, "userId": event.owner_id, "eventType": event.event_type,
        "entityType": event.entity_type, "entityId": event.entity_id, "nodeId": None,
        "sessionId": event.session_id, "occurrenceId": None,
        "occurredAt": _as_utc(event.occurred_at), "recordedAt": _as_utc(event.recorded_at),
        "metadata": event.metadata_json or {}, "idempotencyKey": event.idempotency_key}


def _domain_data(event: DomainEvent) -> dict:
    return {"id": event.id, "userId": event.owner_id, "eventType": event.event_type,
        "entityType": event.entity_type, "entityId": event.entity_id, "nodeId": event.node_id,
        "sessionId": event.session_id, "occurrenceId": event.occurrence_id,
        "occurredAt": _as_utc(event.occurred_at), "recordedAt": _as_utc(event.recorded_at),
        "metadata": event.metadata_json or {}, "idempotencyKey": event.idempotency_key}


async def entity_history(db: AsyncSession, owner_id: str, entity_type: str, entity_id: str,
                         from_at: datetime | None = None, to_at: datetime | None = None,
                         limit: int = 500, offset: int = 0):
    canonical = await list_events(db, owner_id, entity_type=entity_type, entity_id=entity_id,
        from_at=from_at, to_at=to_at, limit=limit + offset, offset=0)
    legacy_query = select(TrackingEvent).where(TrackingEvent.owner_id == owner_id,
        TrackingEvent.entity_type == entity_type, TrackingEvent.entity_id == entity_id)
    if from_at is not None:
        legacy_query = legacy_query.where(TrackingEvent.occurred_at >= from_at)
    if to_at is not None:
        legacy_query = legacy_query.where(TrackingEvent.occurred_at < to_at)
    legacy = list(await db.scalars(legacy_query)) if entity_type in {"session", "focus_group"} else []
    merged = [_domain_data(item) for item in canonical] + [_tracking_data(item) for item in legacy]
    merged.sort(key=lambda item: (item["occurredAt"], item["id"]))
    return merged[offset:offset + limit]


async def user_history(db: AsyncSession, owner_id: str, from_at: datetime | None = None,
                       to_at: datetime | None = None, event_type: str | None = None,
                       limit: int = 500, offset: int = 0):
    canonical = await list_events(db, owner_id, from_at=from_at, to_at=to_at,
        event_types={event_type} if event_type else None, limit=limit + offset)
    legacy_query = select(TrackingEvent).where(TrackingEvent.owner_id == owner_id)
    if from_at is not None:
        legacy_query = legacy_query.where(TrackingEvent.occurred_at >= from_at)
    if to_at is not None:
        legacy_query = legacy_query.where(TrackingEvent.occurred_at < to_at)
    if event_type:
        legacy_query = legacy_query.where(TrackingEvent.event_type == event_type)
    legacy = list(await db.scalars(legacy_query))
    merged = [_domain_data(item) for item in canonical] + [_tracking_data(item) for item in legacy]
    merged.sort(key=lambda item: (item["occurredAt"], item["id"]))
    return merged[offset:offset + limit]
