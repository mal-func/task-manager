from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.dependencies import get_current_user, require_csrf
from app.models import User
from app.responses import success
from .schemas import FocusGroupCreate, FocusGroupMembers, ResumeSession, SessionCorrection, SessionStart
from . import service

router = APIRouter(prefix="/tracking", tags=["tracking"])

def _utc_query(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            422, detail=("INVALID_TIMESTAMP", "Timestamps must include a UTC offset.")
        )
    return value.astimezone(timezone.utc)


def _raise(error):
    if isinstance(error, LookupError):
        raise HTTPException(404, detail=("NOT_FOUND", str(error))) from None
    if isinstance(error, ValueError):
        raise HTTPException(409, detail=("INVALID_TRANSITION", str(error))) from None
    raise error

@router.get("/state")
async def state(
    inactivity_threshold_seconds: int = Query(default=3600, ge=60, le=604800),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    result = await service.get_tracking_state(
        db, user, inactivity_threshold_seconds=inactivity_threshold_seconds
    )
    result["sessions"] = [
        item for item in result["sessions"] if item["status"] != "completed"
    ]
    return success(result)

@router.get("/sessions")
async def sessions(
    from_at: datetime | None = Query(default=None, alias="from"),
    to_at: datetime | None = Query(default=None, alias="to"),
    node_id: str | None = Query(default=None, alias="nodeId"),
    status: Literal["focus", "background", "paused", "completed"] | None = None,
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    from_at = _utc_query(from_at)
    to_at = _utc_query(to_at)
    query = await service.get_tracking_state(db, user)
    values = query["sessions"]
    if node_id:
        values = [item for item in values if item["nodeId"] == node_id]
    if status:
        values = [item for item in values if item["status"] == status]
    if from_at and to_at and to_at <= from_at:
        raise HTTPException(422, detail=("INVALID_RANGE", "The end of the range must follow its start."))
    if from_at:
        values = [
            item for item in values
            if item["endedAt"] is None
            or datetime.fromisoformat(item["endedAt"]) >= from_at
        ]
    if to_at:
        values = [
            item for item in values
            if datetime.fromisoformat(item["startedAt"]) <= to_at
        ]
    return success({"sessions": values})

@router.post("/sessions/start", status_code=201)
async def start(payload: SessionStart, user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    try:
        session_id = await service.start_session(db, user, payload, idempotency_key=idempotency_key)
    except (LookupError, ValueError) as exc:
        _raise(exc)
    return success({"sessionId": session_id}, status_code=201)

async def _transition(session_id, action, mode, user, db, key):
    try:
        result = await service.transition(db, user, session_id, action, mode, idempotency_key=key)
    except (LookupError, ValueError) as exc:
        _raise(exc)
    return success({"sessionId": result, "transition": action})

@router.post("/sessions/{session_id}/pause")
async def pause(session_id: str, user: User = Depends(get_current_user), _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db), key: str | None = Header(default=None, alias="Idempotency-Key")):
    return await _transition(session_id, "pause", None, user, db, key)

@router.post("/sessions/{session_id}/resume")
async def resume(session_id: str, payload: ResumeSession, user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db),
    key: str | None = Header(default=None, alias="Idempotency-Key")):
    return await _transition(session_id, "resume", payload.mode, user, db, key)

@router.post("/sessions/{session_id}/set-mode")
async def set_mode(session_id: str, payload: ResumeSession, user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db),
    key: str | None = Header(default=None, alias="Idempotency-Key")):
    return await _transition(session_id, "set-mode", payload.mode, user, db, key)

@router.post("/sessions/{session_id}/complete")
async def complete(session_id: str, user: User = Depends(get_current_user), _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db), key: str | None = Header(default=None, alias="Idempotency-Key")):
    return await _transition(session_id, "complete", None, user, db, key)

@router.post("/sessions/{session_id}/correct")
async def correct(session_id: str, payload: SessionCorrection, user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db),
    key: str | None = Header(default=None, alias="Idempotency-Key")):
    try:
        await service.correct_session(db, user, session_id, payload, idempotency_key=key)
    except (LookupError, ValueError) as exc:
        _raise(exc)
    return success({"sessionId": session_id, "corrected": True})

@router.get("/focus-groups")
async def groups(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select
    from .models import FocusGroup
    values = await db.scalars(select(FocusGroup).where(FocusGroup.owner_id == user.id).order_by(FocusGroup.started_at.desc()))
    return success({"focusGroups": [{"id": item.id, "title": item.title, "startedAt": item.started_at.isoformat(),
        "endedAt": item.ended_at.isoformat() if item.ended_at else None} for item in values]})

@router.post("/focus-groups", status_code=201)
async def create_group(payload: FocusGroupCreate, user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db),
    key: str | None = Header(default=None, alias="Idempotency-Key")):
    group_id = await service.create_focus_group(db, user, payload.title, idempotency_key=key)
    return success({"focusGroupId": group_id}, status_code=201)

@router.post("/focus-groups/{group_id}/members")
async def add_members(group_id: str, payload: FocusGroupMembers, user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db),
    key: str | None = Header(default=None, alias="Idempotency-Key")):
    try:
        await service.change_group_membership(
            db, user, group_id, payload.session_ids, True, idempotency_key=key
        )
    except (LookupError, ValueError) as exc:
        _raise(exc)
    return success({"focusGroupId": group_id, "sessionIds": payload.session_ids})

@router.delete("/focus-groups/{group_id}/members/{session_id}")
async def remove_member(group_id: str, session_id: str, user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db),
    key: str | None = Header(default=None, alias="Idempotency-Key")):
    try:
        await service.change_group_membership(
            db, user, group_id, [session_id], False, idempotency_key=key
        )
    except (LookupError, ValueError) as exc:
        _raise(exc)
    return success({"focusGroupId": group_id, "sessionId": session_id, "removed": True})

@router.post("/focus-groups/{group_id}/close")
async def close_group(group_id: str, user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db),
    key: str | None = Header(default=None, alias="Idempotency-Key")):
    try:
        await service.close_focus_group(db, user, group_id, idempotency_key=key)
    except (LookupError, ValueError) as exc:
        _raise(exc)
    return success({"focusGroupId": group_id, "closed": True})

@router.get("/metrics")
async def metrics(start: datetime = Query(alias="from"), end: datetime = Query(alias="to"),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    start = _utc_query(start)
    end = _utc_query(end)
    if end <= start:
        raise HTTPException(422, detail=("INVALID_RANGE", "The end of the range must follow its start."))
    return success(await service.get_metrics(db, user, start, end))

@router.post("/sessions/{session_id}/review")
async def review_session(
    session_id: str,
    inactivity_threshold_seconds: int = Query(default=3600, ge=60, le=604800),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
    key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    try:
        await service.acknowledge_inactivity_review(
            db, user, session_id, idempotency_key=key,
            inactivity_threshold_seconds=inactivity_threshold_seconds,
        )
    except (LookupError, ValueError) as exc:
        _raise(exc)
    return success({"sessionId": session_id, "reviewed": True})

@router.post("/sessions/{session_id}/stop")
async def stop(session_id: str, user: User = Depends(get_current_user), _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db), key: str | None = Header(default=None, alias="Idempotency-Key")):
    return await _transition(session_id, "stop", None, user, db, key)

@router.get("/focus-groups/current")
async def current_group(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select
    from .models import FocusGroup, TrackingSessionState, UserTrackingState
    state = await db.get(UserTrackingState, user.id)
    group = await db.get(FocusGroup, state.current_focus_group_id) if state and state.current_focus_group_id else None
    if group is None or group.ended_at is not None:
        return success({"focusGroup": None})
    session_ids = list((await db.scalars(select(TrackingSessionState.session_id).where(
        TrackingSessionState.owner_id == user.id,
        TrackingSessionState.focus_group_id == group.id,
        TrackingSessionState.status == "focus",
    ))).all())
    return success({"focusGroup": {"id": group.id, "title": group.title,
        "startedAt": group.started_at.isoformat(), "sessionIds": session_ids}})
