"""Planning schedule CRUD and calendar read services."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_csrf
from app.domains.planning.models import PlanningSchedule
from app.domains.planning.schemas import ScheduleCreate, SchedulePatch
from app.domains.planning.service import get_schedulable_node, get_scope_node_ids, merged_schedule_payload
from app.models import MemoryNode, User
from app.responses import success

router = APIRouter(prefix="/planning", tags=["planning"])


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def schedule_data(item: PlanningSchedule) -> dict:
    return {
        "id": item.id, "nodeId": item.node_id, "scheduleKind": item.schedule_kind,
        "plannedStartAt": iso(item.planned_start_at), "plannedEndAt": iso(item.planned_end_at),
        "plannedStartDate": item.planned_start_date.isoformat() if item.planned_start_date else None,
        "plannedEndDate": item.planned_end_date.isoformat() if item.planned_end_date else None,
        "deadlineAt": iso(item.deadline_at), "targetDurationSeconds": item.target_duration_seconds,
        "timezone": item.timezone, "status": item.status,
        "createdAt": iso(item.created_at), "updatedAt": iso(item.updated_at),
    }


""Planning schedule CRUD and calendar read services."""
from datetime import date, datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_csrf
from app.domains.planning.models import PlanningSchedule
from app.domains.planning.schemas import ScheduleCreate, SchedulePatch
from app.domains.planning.service import get_schedulable_node, merged_schedule_payload
from app.models import MemoryNode, User
from app.responses import success

router = APIRouter(prefix="/planning", tags=["planning"])


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def schedule_data(item: PlanningSchedule) -> dict:
    return {
        "id": item.id, "nodeId": item.node_id, "scheduleKind": item.schedule_kind,
        "plannedStartAt": iso(item.planned_start_at), "plannedEndAt": iso(item.planned_end_at),
        "plannedStartDate": item.planned_start_date.isoformat() if item.planned_start_date else None,
        "plannedEndDate": item.planned_end_date.isoformat() if item.planned_end_date else None,
        "deadlineAt": iso(item.deadline_at), "targetDurationSeconds": item.target_duration_seconds,
        "timezone": item.timezone, "status": item.status,
        "createdAt": iso(item.created_at), "updatedAt": iso(item.updated_at),
    }


async def require_owned_node(db: AsyncSession, owner_id: str, node_id: str) -> MemoryNode:
    node = await db.scalar(select(MemoryNode).where(
        MemoryNode.id == node_id, MemoryNode.owner_id == owner_id
    ))
    if node is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Schedulable node not found."))
    if node.node_type not in {"life_area", "activity", "subject", "pursuit", "action", "task"}:
        raise HTTPException(400, detail=("INVALID_SCHEDULE_TARGET", "This node type cannot be scheduled."))
    return node


@router.get("/schedules")
async def list_schedules(
    from_at: datetime | None = Query(default=None, alias="from"),
    to_at: datetime | None = Query(default=None, alias="to"),
    node_id: str | None = Query(default=None, alias="nodeId"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(PlanningSchedule).where(PlanningSchedule.owner_id == user.id)
    if node_id:
        query = query.where(PlanningSchedule.node_id == node_id)
    if from_at:
        query = query.where(
            (PlanningSchedule.planned_end_at.is_(None) | (PlanningSchedule.planned_end_at >= from_at))
            & (PlanningSchedule.planned_end_date.is_(None) | (PlanningSchedule.planned_end_date >= from_at.date()))
        )
    if to_at:
        query = query.where(
            (PlanningSchedule.planned_start_at.is_(None) | (PlanningSchedule.planned_start_at <= to_at))
            & (PlanningSchedule.planned_start_date.is_(None) | (PlanningSchedule.planned_start_date <= to_at.date()))
        )
    rows = await db.scalars(query.order_by(PlanningSchedule.created_at.desc()))
    return success({"schedules": [schedule_data(row) for row in rows]})


@router.post("/schedules")
async def create_schedule(
    payload: ScheduleCreate,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    try:
        await get_schedulable_node(db, user.id, payload.node_id)
    except LookupError as exc:
        raise HTTPException(404, detail=("NOT_FOUND", str(exc))) from None
    except ValueError as exc:
        raise HTTPException(400, detail=("INVALID_SCHEDULE_TARGET", str(exc))) from None
    now = utc_now()
    values = payload.model_dump()
    item = PlanningSchedule(
        id=str(uuid4()), owner_id=user.id, **values, created_at=now, updated_at=now
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return success({"schedule": schedule_data(item)}, status_code=201)


@router.patch("/schedules/{schedule_id}")
async def update_schedule(
    schedule_id: str,
    payload: SchedulePatch,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    item = await db.scalar(select(PlanningSchedule).where(
        PlanningSchedule.id == schedule_id, PlanningSchedule.owner_id == user.id
    ))
    if item is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Planning schedule not found."))
    changes = payload.model_dump(exclude_unset=True)
    try:
        validated = merged_schedule_payload(item, changes)
    except Exception as exc:
        raise HTTPException(400, detail=("VALIDATION_ERROR", str(exc))) from None
    for key, value in validated.model_dump().items():
        setattr(item, key, value)
    if "status" in changes:
        item.status = changes["status"]
    item.updated_at = utc_now()
    await db.commit()
    await db.refresh(item)
    return success({"schedule": schedule_data(item)})


@router.delete("/schedules/{schedule_id}")
async def delete_schedule(
    schedule_id: str,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    item = await db.scalar(select(PlanningSchedule).where(
        PlanningSchedule.id == schedule_id, PlanningSchedule.owner_id == user.id
    ))
    if item is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Planning schedule not found."))
    item.status = "cancelled"
    item.updated_at = utc_now()
    await db.commit()
    return success({"deleted": True, "id": schedule_id})


@router.get("/calendar")
async def planning_calendar(
    from_at: datetime = Query(alias="from"),
    to_at: datetime = Query(alias="to"),
    scope_node_id: str | None = Query(default=None, alias="scopeNodeId"),
    include_unscheduled: bool = Query(default=False, alias="includeUnscheduled"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if from_at.tzinfo is None or to_at.tzinfo is None or to_at < from_at:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "from and to must be offset-aware and ordered."))
    from sqlalchemy import and_, or_

    datetime_window = and_(
        or_(PlanningSchedule.planned_start_at.is_(None), PlanningSchedule.planned_start_at <= to_at),
        or_(PlanningSchedule.planned_end_at.is_(None), PlanningSchedule.planned_end_at >= from_at),
        or_(PlanningSchedule.planned_start_at.is_not(None), PlanningSchedule.planned_end_at.is_not(None)),
    )
    date_window = and_(
        or_(PlanningSchedule.planned_start_date.is_(None), PlanningSchedule.planned_start_date <= to_at.date()),
        or_(PlanningSchedule.planned_end_date.is_(None), PlanningSchedule.planned_end_date >= from_at.date()),
        or_(PlanningSchedule.planned_start_date.is_not(None), PlanningSchedule.planned_end_date.is_not(None)),
    )
    deadline_window = PlanningSchedule.deadline_at.between(from_at, to_at)
    period_window = or_(
        and_(
            or_(PlanningSchedule.planned_start_at.is_not(None), PlanningSchedule.planned_end_at.is_not(None)),
            or_(PlanningSchedule.planned_start_at.is_(None), PlanningSchedule.planned_start_at <= to_at),
            or_(PlanningSchedule.planned_end_at.is_(None), PlanningSchedule.planned_end_at >= from_at),
            PlanningSchedule.planned_start_date.is_(None),
            PlanningSchedule.planned_end_date.is_(None),
        ),
        and_(
            or_(PlanningSchedule.planned_start_date.is_not(None), PlanningSchedule.planned_end_date.is_not(None)),
            or_(PlanningSchedule.planned_start_date.is_(None), PlanningSchedule.planned_start_date <= to_at.date()),
            or_(PlanningSchedule.planned_end_date.is_(None), PlanningSchedule.planned_end_date >= from_at.date()),
            PlanningSchedule.planned_start_at.is_(None),
            PlanningSchedule.planned_end_at.is_(None),
        ),
    )
    deadline_window = PlanningSchedule.deadline_at.between(from_at, to_at)
    query = select(PlanningSchedule).where(
        PlanningSchedule.owner_id == user.id,
        PlanningSchedule.status == "active",
        or_(period_window, deadline_window),
    )
    scope_node_ids = None
    if scope_node_id:
        try:
            scope_node_ids = await get_scope_node_ids(db, user.id, scope_node_id)
        except LookupError as exc:
            raise HTTPException(404, detail=("NOT_FOUND", str(exc))) from None
        query = query.where(PlanningSchedule.node_id.in_(scope_node_ids))
    rows = list(await db.scalars(query.order_by(PlanningSchedule.planned_start_at, PlanningSchedule.planned_start_date)))
    unscheduled = []
    if include_unscheduled:
        scheduled_node_ids = select(PlanningSchedule.node_id).where(
            PlanningSchedule.owner_id == user.id, PlanningSchedule.status == "active"
        )
        nodes_query = select(MemoryNode).where(
            MemoryNode.owner_id == user.id,
            MemoryNode.node_type.in_(["life_area", "activity", "subject", "pursuit", "action", "task"]),
            MemoryNode.id.not_in(scheduled_node_ids),
        )
        if scope_node_ids is not None:
            nodes_query = nodes_query.where(MemoryNode.id.in_(scope_node_ids))
        unscheduled = [
            {"id": node.id, "type": node.node_type, "title": node.title}
            for node in await db.scalars(nodes_query.order_by(MemoryNode.title))
        ]
    return success({
        "from": iso(from_at), "to": iso(to_at),
        "schedules": [schedule_data(row) for row in rows],
        "unscheduledNodes": unscheduled,
    })
