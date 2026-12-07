"""Read/query contracts for the canonical append-only event log."""
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from .models import DomainEvent
from .repository import list_events


def _as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _domain_data(event: DomainEvent) -> dict:
    return {
        "id": event.id,
        "userId": event.owner_id,
        "eventType": event.event_type,
        "entityType": event.entity_type,
        "entityId": event.entity_id,
        "nodeId": event.node_id,
        "sessionId": event.session_id,
        "occurrenceId": event.occurrence_id,
        "occurredAt": _as_utc(event.occurred_at),
        "recordedAt": _as_utc(event.recorded_at),
        "metadata": event.metadata_json or {},
        "idempotencyKey": event.idempotency_key,
    }


async def entity_history(
    db: AsyncSession,
    owner_id: str,
    entity_type: str,
    entity_id: str,
    from_at: datetime | None = None,
    to_at: datetime | None = None,
    limit: int = 500,
    offset: int = 0,
):
    rows = await list_events(
        db,
        owner_id,
        entity_type=entity_type,
        entity_id=entity_id,
        from_at=from_at,
        to_at=to_at,
        limit=limit,
        offset=offset,
    )
    return [_domain_data(item) for item in rows]


async def user_history(
    db: AsyncSession,
    owner_id: str,
    from_at: datetime | None = None,
    to_at: datetime | None = None,
    event_type: str | None = None,
    limit: int = 500,
    offset: int = 0,
):
    rows = await list_events(
        db,
        owner_id,
        from_at=from_at,
        to_at=to_at,
        event_types={event_type} if event_type else None,
        limit=limit,
        offset=offset,
    )
    return [_domain_data(item) for item in rows]
