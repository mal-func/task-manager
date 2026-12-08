"""Persistence queries for append-only domain events."""
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from .models import DomainEvent


async def get_by_idempotency_key(db: AsyncSession, owner_id: str, key: str):
    return await db.scalar(select(DomainEvent).where(
        DomainEvent.owner_id == owner_id, DomainEvent.idempotency_key == key
    ))

async def get_by_idempotency_key_current(db: AsyncSession, owner_id: str, key: str):
    """Read the latest committed key owner after a uniqueness race.

    MySQL REPEATABLE READ can leave a plain SELECT on the request's earlier
    snapshot after a competing insert commits. A locking read is a current read.
    """
    return await db.scalar(
        select(DomainEvent)
        .where(DomainEvent.owner_id == owner_id, DomainEvent.idempotency_key == key)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def append(db: AsyncSession, event: DomainEvent) -> DomainEvent:
    db.add(event)
    await db.flush()
    return event


async def list_events(db: AsyncSession, owner_id: str, *, entity_type: str | None = None,
                      entity_id: str | None = None, node_ids: set[str] | None = None,
                      from_at: datetime | None = None, to_at: datetime | None = None,
                      event_types: set[str] | None = None, limit: int = 500, offset: int = 0):
    query = select(DomainEvent).where(DomainEvent.owner_id == owner_id)
    if entity_type is not None:
        query = query.where(DomainEvent.entity_type == entity_type)
    if entity_id is not None:
        query = query.where(DomainEvent.entity_id == entity_id)
    if node_ids is not None:
        query = query.where(DomainEvent.node_id.in_(node_ids))
    if from_at is not None:
        query = query.where(DomainEvent.occurred_at >= from_at)
    if to_at is not None:
        query = query.where(DomainEvent.occurred_at < to_at)
    if event_types:
        query = query.where(DomainEvent.event_type.in_(event_types))
    query = query.order_by(DomainEvent.occurred_at.asc(), DomainEvent.id.asc())
    rows = await db.scalars(query.limit(limit).offset(offset))
    return list(rows)
