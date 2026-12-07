"""Read/query contracts for event history."""
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from .repository import list_events


async def entity_history(db: AsyncSession, owner_id: str, entity_type: str, entity_id: str,
                         from_at: datetime | None = None, to_at: datetime | None = None,
                         limit: int = 500, offset: int = 0):
    return await list_events(db, owner_id, entity_type=entity_type, entity_id=entity_id,
                             from_at=from_at, to_at=to_at, limit=limit, offset=offset)


async def user_history(db: AsyncSession, owner_id: str, from_at: datetime | None = None,
                       to_at: datetime | None = None, event_type: str | None = None,
                       limit: int = 500, offset: int = 0):
    types = {event_type} if event_type else None
    return await list_events(db, owner_id, from_at=from_at, to_at=to_at,
                             event_types=types, limit=limit, offset=offset)
