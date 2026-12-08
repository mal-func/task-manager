"""Read-only timeline endpoints."""
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.responses import success
from .actual_timeline import reconstruct_actual_timeline
from .planning_timeline import reconstruct_planning_timeline
from .contextual_timeline import reconstruct_contextual_timeline

router = APIRouter(prefix="/timeline", tags=["timeline"])


def _check_range(start: datetime, end: datetime):
    if start.tzinfo is None or end.tzinfo is None:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "Timeline boundaries must include a UTC offset."))
    if end <= start:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "to must be later than from."))


@router.get("/actual")
async def actual(from_at: datetime = Query(alias="from"), to_at: datetime = Query(alias="to"),
    timezone_name: str = Query(default="UTC", alias="timezone"),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _check_range(from_at, to_at)
    try:
        ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "timezone must be a valid IANA timezone.")) from None
    try:
        return success(await reconstruct_actual_timeline(db, user.id, from_at, to_at, timezone_name=timezone_name))
    except ValueError as exc:
        raise HTTPException(400, detail=("VALIDATION_ERROR", str(exc))) from None


@router.get("/planned")
async def planned(from_at: datetime = Query(alias="from"), to_at: datetime = Query(alias="to"),
    scope_node_id: str | None = Query(default=None, alias="scopeNodeId"),
    include_unscheduled: bool = Query(default=False, alias="includeUnscheduled"),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _check_range(from_at, to_at)
    try:
        return success(await reconstruct_planning_timeline(db, user.id, from_at, to_at,
            scope_node_id, include_unscheduled))
    except LookupError as exc:
        raise HTTPException(404, detail=("NOT_FOUND", str(exc))) from None
    except ValueError as exc:
        raise HTTPException(400, detail=("VALIDATION_ERROR", str(exc))) from None
    except RuntimeError as exc:
        raise HTTPException(503, detail=("DEPENDENCY_NOT_AVAILABLE", str(exc))) from None


@router.get("/contextual/{node_id}")
async def contextual(node_id: str, from_at: datetime | None = Query(default=None, alias="from"),
    to_at: datetime | None = Query(default=None, alias="to"),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if from_at and (from_at.tzinfo is None or from_at.utcoffset() is None):
        raise HTTPException(400, detail=("VALIDATION_ERROR", "from must include a UTC offset."))
    if to_at and (to_at.tzinfo is None or to_at.utcoffset() is None):
        raise HTTPException(400, detail=("VALIDATION_ERROR", "to must include a UTC offset."))
    if from_at and to_at and to_at <= from_at:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "to must be later than from."))
    try:
        return success(await reconstruct_contextual_timeline(db, user.id, node_id, from_at, to_at))
    except LookupError as exc:
        raise HTTPException(404, detail=("NOT_FOUND", str(exc))) from None
