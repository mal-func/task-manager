"""Single event-writing boundary used by domain services.

The recorder flushes but never commits: callers can insert the event in the same
transaction as the state transition it describes.
"""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession
from .models import DomainEvent
from .repository import append, get_by_idempotency_key


def utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Event timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


async def record_event(db: AsyncSession, *, owner_id: str, event_type: str,
                       entity_type: str, entity_id: str, occurred_at: datetime,
                       node_id: str | None = None, session_id: str | None = None,
                       occurrence_id: str | None = None, metadata: dict | None = None,
                       idempotency_key: str | None = None) -> DomainEvent:
    if not all((owner_id, event_type.strip(), entity_type.strip(), entity_id.strip())):
        raise ValueError("owner, event type, entity type and entity id are required")
    timestamp = utc(occurred_at)
    if idempotency_key:
        existing = await get_by_idempotency_key(db, owner_id, idempotency_key)
        if existing:
            return existing
    event = DomainEvent(
        id=str(uuid4()), owner_id=owner_id, event_type=event_type.strip(),
        entity_type=entity_type.strip(), entity_id=entity_id.strip(), node_id=node_id,
        session_id=session_id, occurrence_id=occurrence_id, occurred_at=timestamp,
        metadata_json=metadata or {}, idempotency_key=idempotency_key,
    )
    return await append(db, event)
