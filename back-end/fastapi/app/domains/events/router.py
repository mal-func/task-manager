"""Authenticated event history API. No update/delete operation is exposed."""
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.responses import success
from . import queries

router = APIRouter(prefix="/events", tags=["events"])


def _utc(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        raise HTTPException(400, detail=("VALIDATION_ERROR", "Date range values must include a UTC offset."))
    return value


def _data(event):
    return {
        "id": event.id, "userId": event.owner_id, "eventType": event.event_type,
        "entityType": event.entity_type, "entityId": event.entity_id, "nodeId": event.node_id,
        "sessionId": event.session_id, "occurrenceId": event.occurrence_id,
        "occurredAt": event.occurred_at.isoformat(), "recordedAt": event.recorded_at.isoformat(),
        "metadata": event.metadata_json or {}, "idempotencyKey": event.idempotency_key,
    }


@router.get("")
async def list_history(
    from_at: datetime | None = Query(default=None, alias="from"),
    to_at: datetime | None = Query(default=None, alias="to"),
    event_type: str | None = Query(default=None, alias="eventType"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    from_at, to_at = _utc(from_at), _utc(to_at)
    if from_at and to_at and to_at <= from_at:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "to must be later than from."))
    rows = await queries.user_history(db, user.id, from_at, to_at, event_type, limit, offset)
    return success({"events": [_data(row) for row in rows], "rangeSemantics": "[from,to)"})


@router.get("/{entity_type}/{entity_id}")
async def get_entity_events(
    entity_type: str, entity_id: str,
    from_at: datetime | None = Query(default=None, alias="from"),
    to_at: datetime | None = Query(default=None, alias="to"),
    limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    from_at, to_at = _utc(from_at), _utc(to_at)
    if from_at and to_at and to_at <= from_at:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "to must be later than from."))
    rows = await queries.entity_history(db, user.id, entity_type, entity_id, from_at, to_at, limit, offset)
    return success({"events": [_data(row) for row in rows], "rangeSemantics": "[from,to)"})


@router.get("/{entity_type}/{entity_id}/history")
async def get_entity_history(entity_type: str, entity_id: str,
    from_at: datetime | None = Query(default=None, alias="from"),
    to_at: datetime | None = Query(default=None, alias="to"),
    limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await get_entity_events(entity_type, entity_id, from_at, to_at, limit, offset, user, db)
