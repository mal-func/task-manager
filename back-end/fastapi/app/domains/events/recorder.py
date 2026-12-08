"""Single event-writing boundary used by domain services.

The recorder flushes but never commits: callers can insert the event in the same
transaction as the state transition it describes.
"""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from .models import DomainEvent
from .repository import append, get_by_idempotency_key, get_by_idempotency_key_current


def utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Event timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


def _matches(existing: DomainEvent, *, event_type: str, entity_type: str, entity_id: str,
             occurred_at: datetime, node_id: str | None, session_id: str | None,
             occurrence_id: str | None, metadata: dict) -> bool:
    return (
        existing.event_type == event_type
        and existing.entity_type == entity_type
        and existing.entity_id == entity_id
        and utc(existing.occurred_at) == occurred_at
        and existing.node_id == node_id
        and existing.session_id == session_id
        and existing.occurrence_id == occurrence_id
        and (existing.metadata_json or {}) == metadata
    )


async def record_event(db: AsyncSession, *, owner_id: str, event_type: str,
                       entity_type: str, entity_id: str, occurred_at: datetime,
                       node_id: str | None = None, session_id: str | None = None,
                       occurrence_id: str | None = None, metadata: dict | None = None,
                       idempotency_key: str | None = None) -> DomainEvent:
    if not all((owner_id, event_type.strip(), entity_type.strip(), entity_id.strip())):
        raise ValueError("owner, event type, entity type and entity id are required")
    timestamp = utc(occurred_at)
    normalized_type, normalized_entity_type, normalized_entity_id = (
        event_type.strip(), entity_type.strip(), entity_id.strip()
    )
    event_metadata = metadata or {}
    if idempotency_key:
        existing = await get_by_idempotency_key(db, owner_id, idempotency_key)
        if existing:
            if not _matches(existing, event_type=normalized_type, entity_type=normalized_entity_type,
                entity_id=normalized_entity_id, occurred_at=timestamp, node_id=node_id,
                session_id=session_id, occurrence_id=occurrence_id, metadata=event_metadata):
                raise ValueError("Idempotency key was reused with a different event payload")
            return existing
    event = DomainEvent(
        id=str(uuid4()), owner_id=owner_id, event_type=normalized_type,
        entity_type=normalized_entity_type, entity_id=normalized_entity_id, node_id=node_id,
        session_id=session_id, occurrence_id=occurrence_id, occurred_at=timestamp,
        metadata_json=event_metadata, idempotency_key=idempotency_key,
    )
    if not idempotency_key:
        return await append(db, event)
    try:
        # The unique index is the concurrency authority. A savepoint lets a
        # duplicate request recover without aborting the caller's outer unit of work.
        async with db.begin_nested():
            return await append(db, event)
    except IntegrityError:
        # Use a locking/current read after the unique-key race. Under MySQL
        # REPEATABLE READ, the request's earlier consistent-read snapshot may
        # not contain the competing transaction that just committed.
        existing = await get_by_idempotency_key_current(db, owner_id, idempotency_key)
        if existing and _matches(existing, event_type=normalized_type,
            entity_type=normalized_entity_type, entity_id=normalized_entity_id,
            occurred_at=timestamp, node_id=node_id, session_id=session_id,
            occurrence_id=occurrence_id, metadata=event_metadata):
            return existing
        if existing:
            raise ValueError("Idempotency key was reused with a different event payload") from None
        raise
