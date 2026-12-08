from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_csrf
from app.domains.tracking.models import TrackingSessionState
from app.models import MemoryNode, MemoryRelationship, MemorySession, User
from app.responses import success
from app.schemas import (
    MemoryNodeCreate, MemoryNodeUpdate, MemoryRelationshipCreate,
    MemorySessionCreate, MemorySessionUpdate, TimerStartRequest,
)

router = APIRouter(prefix="/memory", tags=["personal memory"])

def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

def node_data(node: MemoryNode) -> dict:
    return {
        "id": node.id, "type": node.node_type, "title": node.title,
        "description": node.description, "properties": node.properties or {},
        "status": node.status, "createdAt": iso(node.created_at), "updatedAt": iso(node.updated_at),
    }

def relationship_data(edge: MemoryRelationship) -> dict:
    return {
        "id": edge.id, "sourceId": edge.source_node_id, "targetId": edge.target_node_id,
        "type": edge.relationship_type, "properties": edge.properties or {},
        "createdAt": iso(edge.created_at),
    }

def hierarchy_parent_map(edges: list[MemoryRelationship]) -> dict[str, str]:
    parents: dict[str, str] = {}
    for edge in edges:
        if edge.relationship_type == "part of":
            parents[edge.source_node_id] = edge.target_node_id
        elif edge.relationship_type == "contains":
            parents[edge.target_node_id] = edge.source_node_id
    return parents


def hierarchy_link_error(child_id: str, parent_id: str, parents: dict[str, str]) -> str | None:
    if child_id in parents:
        return "An item can have only one primary place in the hierarchy."
    current = parent_id
    visited: set[str] = set()
    while current in parents and current not in visited:
        if current == child_id:
            return "This hierarchy connection would create a cycle."
        visited.add(current)
        current = parents[current]
    if current == child_id:
        return "This hierarchy connection would create a cycle."
    return None


def legacy_session_filter():
    """Keep tracking-owned sessions out of legacy MemorySession read APIs."""
    return ~exists(select(TrackingSessionState.session_id).where(
        TrackingSessionState.session_id == MemorySession.id
    ))


def session_data(session: MemorySession) -> dict:
    return {
        "id": session.id, "nodeId": session.node_id, "title": session.title,
        "startedAt": iso(session.started_at), "endedAt": iso(session.ended_at),
        "contextBefore": session.context_before, "notes": session.notes,
        "nextStep": session.next_step, "createdAt": iso(session.created_at),
        "timerState": session.timer_state, "stateStartedAt": iso(session.state_started_at),
        "accumulatedSeconds": session.accumulated_seconds, "breakSeconds": session.break_seconds,
        "breakStartedAt": iso(session.break_started_at),
    }

@router.get("/graph")
async def get_graph(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    nodes = await db.scalars(
        select(MemoryNode).where(MemoryNode.owner_id == user.id)
        .order_by(MemoryNode.updated_at.desc())
    )
    edges = await db.scalars(
        select(MemoryRelationship).where(MemoryRelationship.owner_id == user.id)
        .order_by(MemoryRelationship.created_at.desc())
    )
    sessions = await db.scalars(
        select(MemorySession).where(
            MemorySession.owner_id == user.id, legacy_session_filter()
        ).order_by(MemorySession.started_at.desc()).limit(1000)
    )
    return success({
        "nodes": [node_data(n) for n in nodes],
        "relationships": [relationship_data(e) for e in edges],
        "sessions": [session_data(s) for s in sessions],
    })

@router.post("/nodes")
async def create_node(
    payload: MemoryNodeCreate,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    node = MemoryNode(
        id=str(uuid4()), owner_id=user.id, node_type=payload.type.strip(),
        title=payload.title.strip(), description=payload.description,
        properties=payload.properties, status=payload.status,
    )
    db.add(node)
    await db.commit()
    await db.refresh(node)
    return success({"node": node_data(node)}, status_code=201)

@router.patch("/nodes/{node_id}")
async def update_node(
    node_id: str,
    payload: MemoryNodeUpdate,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    node = await db.scalar(select(MemoryNode).where(MemoryNode.id == node_id, MemoryNode.owner_id == user.id))
    if node is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Memory item not found."))
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "type":
            node.node_type = value.strip() if value else value
        elif field == "title":
            node.title = value.strip() if value else value
        else:
            setattr(node, field, value)
    node.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(node)
    return success({"node": node_data(node)})

@router.delete("/nodes/{node_id}")
async def delete_node(
    node_id: str,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    node = await db.scalar(select(MemoryNode).where(MemoryNode.id == node_id, MemoryNode.owner_id == user.id))
    if node is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Memory item not found."))
    tracking_reference = await db.scalar(
        select(TrackingSessionState.session_id)
        .join(MemorySession, MemorySession.id == TrackingSessionState.session_id)
        .where(MemorySession.owner_id == user.id, MemorySession.node_id == node_id)
        .limit(1)
    )
    if tracking_reference is not None:
        raise HTTPException(
            409,
            detail=("TRACKING_SESSION_EXISTS",
                    "Move or complete tracking sessions before deleting this item."),
        )
    await db.execute(delete(MemoryRelationship).where(
        MemoryRelationship.owner_id == user.id,
        (MemoryRelationship.source_node_id == node_id) | (MemoryRelationship.target_node_id == node_id),
    ))
    await db.execute(update(MemorySession).where(
        MemorySession.owner_id == user.id, MemorySession.node_id == node_id,
        legacy_session_filter()
    ).values(node_id=None))
    await db.delete(node)
    await db.commit()
    return success({"deleted": True, "id": node_id})

@router.post("/relationships")
async def create_relationship(
    payload: MemoryRelationshipCreate,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    if payload.source_id == payload.target_id:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "An item cannot be related to itself."))
    ids = {payload.source_id, payload.target_id}
    owned = set((await db.scalars(
        select(MemoryNode.id).where(MemoryNode.owner_id == user.id, MemoryNode.id.in_(ids))
    )).all())
    if owned != ids:
        raise HTTPException(404, detail=("NOT_FOUND", "One or both connected items were not found."))
    relationship_type = payload.type.strip()
    if relationship_type in {"part of", "contains"}:
        child_id, parent_id = (
            (payload.source_id, payload.target_id)
            if relationship_type == "part of"
            else (payload.target_id, payload.source_id)
        )
        existing_edges = await db.scalars(select(MemoryRelationship).where(
            MemoryRelationship.owner_id == user.id,
            MemoryRelationship.relationship_type.in_(["part of", "contains"]),
        ))
        error = hierarchy_link_error(child_id, parent_id, hierarchy_parent_map(list(existing_edges)))
        if error:
            raise HTTPException(409, detail=("HIERARCHY_CONFLICT", error))
    edge = MemoryRelationship(
        id=str(uuid4()), owner_id=user.id, source_node_id=payload.source_id,
        target_node_id=payload.target_id, relationship_type=relationship_type,
        properties=payload.properties,
    )
    db.add(edge)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, detail=("CONFLICT", "That relationship already exists.")) from None
    await db.refresh(edge)
    return success({"relationship": relationship_data(edge)}, status_code=201)

@router.delete("/relationships/{relationship_id}")
async def delete_relationship(
    relationship_id: str,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    edge = await db.scalar(select(MemoryRelationship).where(
        MemoryRelationship.id == relationship_id, MemoryRelationship.owner_id == user.id
    ))
    if edge is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Relationship not found."))
    await db.delete(edge)
    await db.commit()
    return success({"deleted": True, "id": relationship_id})

@router.get("/sessions")
async def get_sessions(
    limit: int = 50,
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    page_limit = min(max(limit, 1), 100)
    page_offset = max(offset, 0)
    total = await db.scalar(select(func.count()).select_from(MemorySession).where(
        MemorySession.owner_id == user.id, legacy_session_filter()
    ))
    sessions = await db.scalars(
        select(MemorySession)
        .where(MemorySession.owner_id == user.id, legacy_session_filter())
        .order_by(MemorySession.started_at.desc())
        .limit(page_limit)
        .offset(page_offset)
    )
    return success({
        "sessions": [session_data(session) for session in sessions],
        "pagination": {"limit": page_limit, "offset": page_offset, "total": total or 0},
    })

@router.get("/nodes/{node_id}/sessions")
async def get_node_sessions(
    node_id: str,
    limit: int = 50,
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    node = await db.scalar(select(MemoryNode.id).where(
        MemoryNode.id == node_id, MemoryNode.owner_id == user.id
    ))
    if node is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Memory item not found."))
    total = await db.scalar(select(func.count()).select_from(MemorySession).where(
        MemorySession.owner_id == user.id, MemorySession.node_id == node_id,
        legacy_session_filter()
    ))
    sessions = await db.scalars(
        select(MemorySession)
        .where(MemorySession.owner_id == user.id, MemorySession.node_id == node_id,
            legacy_session_filter())
        .order_by(MemorySession.started_at.desc())
        .limit(min(max(limit, 1), 100))
        .offset(max(offset, 0))
    )
    page_limit = min(max(limit, 1), 100)
    page_offset = max(offset, 0)
    return success({
        "sessions": [session_data(session) for session in sessions],
        "pagination": {"limit": page_limit, "offset": page_offset, "total": total or 0},
    })

@router.post("/sessions")
async def create_session(
    payload: MemorySessionCreate,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    if payload.node_id:
        node = await db.scalar(select(MemoryNode.id).where(
            MemoryNode.id == payload.node_id, MemoryNode.owner_id == user.id
        ))
        if node is None:
            raise HTTPException(404, detail=("NOT_FOUND", "Memory item not found."))
    session = MemorySession(
        id=str(uuid4()), owner_id=user.id, node_id=payload.node_id,
        title=payload.title.strip(), started_at=payload.started_at,
        context_before=payload.context_before, timer_state="active",
        state_started_at=payload.started_at, accumulated_seconds=0, break_seconds=0,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return success({"session": session_data(session)}, status_code=201)

@router.patch("/sessions/{session_id}")
async def update_session(
    session_id: str,
    payload: MemorySessionUpdate,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    session = await db.scalar(select(MemorySession).where(
        MemorySession.id == session_id, MemorySession.owner_id == user.id
    ))
    if session is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Session not found."))
    tracking_owned = await db.scalar(select(TrackingSessionState.session_id).where(
        TrackingSessionState.session_id == session_id
    ))
    if tracking_owned is not None:
        raise HTTPException(404, detail=("NOT_FOUND", "Session not found."))
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(session, field, value)
    if payload.ended_at is not None:
        session.timer_state = "completed"
        session.state_started_at = None
        session.break_started_at = None
    await db.commit()
    await db.refresh(session)
    return success({"session": session_data(session)})

def elapsed_seconds(started_at: datetime | None, now: datetime) -> int:
    if started_at is None: return 0
    if started_at.tzinfo is None and now.tzinfo is not None: now = now.replace(tzinfo=None)
    elif started_at.tzinfo is not None and now.tzinfo is None: started_at = started_at.replace(tzinfo=None)
    return max(0, int((now - started_at).total_seconds()))

async def pause_timer_session(session: MemorySession, now: datetime) -> None:
    if session.timer_state == "active": session.accumulated_seconds += elapsed_seconds(session.state_started_at, now)
    elif session.timer_state == "break":
        session.break_seconds += elapsed_seconds(session.break_started_at, now)
        session.break_started_at = None
    session.timer_state = "paused"
    session.state_started_at = None

@router.get("/timer")
async def get_timer_state(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    active = await db.scalar(select(MemorySession).where(MemorySession.owner_id == user.id, MemorySession.timer_state.in_(["active", "break"])).order_by(MemorySession.started_at.desc()))
    if active is None:
        active = MemorySession(id=str(uuid4()), owner_id=user.id, node_id=None, title="General / Unassigned", started_at=now, timer_state="active", state_started_at=now, accumulated_seconds=0, break_seconds=0)
        db.add(active); await db.commit(); await db.refresh(active)
    paused = await db.scalars(select(MemorySession).where(MemorySession.owner_id == user.id, MemorySession.timer_state == "paused").order_by(MemorySession.started_at.desc()).limit(50))
    return success({"active": session_data(active), "paused": [session_data(item) for item in paused]})

@router.post("/timer/start")
async def start_timer(payload: TimerStartRequest, user: User = Depends(get_current_user), _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    if payload.node_id:
        node = await db.scalar(select(MemoryNode).where(MemoryNode.id == payload.node_id, MemoryNode.owner_id == user.id))
        if node is None: raise HTTPException(404, detail=("NOT_FOUND", "Activity or task not found."))
        if node.node_type not in {"activity", "task"}: raise HTTPException(400, detail=("INVALID_TIMER_TARGET", "Timers can be attached to activities or tasks."))
        title = node.title
    else: title = "General / Unassigned"
    current = await db.scalar(select(MemorySession).where(MemorySession.owner_id == user.id, MemorySession.timer_state.in_(["active", "break"])).order_by(MemorySession.started_at.desc()))
    if current and current.node_id == payload.node_id:
        if current.timer_state == "break":
            current.break_seconds += elapsed_seconds(current.break_started_at, now); current.break_started_at = None; current.timer_state = "active"; current.state_started_at = now
        await db.commit(); await db.refresh(current); return success({"session": session_data(current)})
    if current: await pause_timer_session(current, now)
    target = await db.scalar(select(MemorySession).where(MemorySession.owner_id == user.id, MemorySession.node_id == payload.node_id, MemorySession.timer_state == "paused").order_by(MemorySession.started_at.desc()))
    if target: target.timer_state = "active"; target.state_started_at = now; target.ended_at = None
    else:
        target = MemorySession(id=str(uuid4()), owner_id=user.id, node_id=payload.node_id, title=title, started_at=now, timer_state="active", state_started_at=now, accumulated_seconds=0, break_seconds=0); db.add(target)
    await db.commit(); await db.refresh(target); return success({"session": session_data(target)})

@router.post("/timer/break")
async def start_timer_break(user: User = Depends(get_current_user), _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    active = await db.scalar(select(MemorySession).where(MemorySession.owner_id == user.id, MemorySession.timer_state == "active"))
    if active is None: raise HTTPException(409, detail=("NO_ACTIVE_TIMER", "There is no active timer to pause for a break."))
    active.accumulated_seconds += elapsed_seconds(active.state_started_at, now); active.state_started_at = None; active.break_started_at = now; active.timer_state = "break"
    await db.commit(); await db.refresh(active); return success({"session": session_data(active)})

@router.post("/timer/resume")
async def resume_timer(user: User = Depends(get_current_user), _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    active = await db.scalar(select(MemorySession).where(MemorySession.owner_id == user.id, MemorySession.timer_state == "break"))
    if active is None: raise HTTPException(409, detail=("NO_ACTIVE_BREAK", "There is no break in progress."))
    active.break_seconds += elapsed_seconds(active.break_started_at, now); active.break_started_at = None; active.timer_state = "active"; active.state_started_at = now
    await db.commit(); await db.refresh(active); return success({"session": session_data(active)})

@router.post("/timer/stop")
async def stop_timer(user: User = Depends(get_current_user), _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    active = await db.scalar(select(MemorySession).where(MemorySession.owner_id == user.id, MemorySession.timer_state.in_(["active", "break"])))
    if active is None: raise HTTPException(409, detail=("NO_ACTIVE_TIMER", "There is no timer to stop."))
    if active.timer_state == "active": active.accumulated_seconds += elapsed_seconds(active.state_started_at, now)
    else: active.break_seconds += elapsed_seconds(active.break_started_at, now)
    active.timer_state = "completed"; active.ended_at = now; active.state_started_at = None; active.break_started_at = None
    await db.commit(); await db.refresh(active); return success({"session": session_data(active)})