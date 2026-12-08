"""HTTP adapter for planning schedules and calendar read models."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.dependencies import get_current_user, require_csrf
from app.domains.events.recorder import record_event
from app.domains.planning.models import PlanningSchedule
from app.domains.planning.schemas import ScheduleCreate, SchedulePatch
from app.domains.planning.service import (
    get_schedulable_node,
    get_scope_node_ids,
    merged_schedule_payload,
)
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
        "id": item.id,
        "nodeId": item.node_id,
        "scheduleKind": item.schedule_kind,
        "plannedStartAt": iso(item.planned_start_at),
        "plannedEndAt": iso(item.planned_end_at),
        "plannedStartDate": item.planned_start_date.isoformat() if item.planned_start_date else None,
        "plannedEndDate": item.planned_end_date.isoformat() if item.planned_end_date else None,
        "deadlineAt": iso(item.deadline_at),
        "targetDurationSeconds": item.target_duration_seconds,
        "timezone": item.timezone,
        "status": item.status,
        "createdAt": iso(item.created_at),
        "updatedAt": iso(item.updated_at),
        "idempotencyKey": item.idempotency_key,
    }


@router.get("/schedules")
async def list_schedules(
    from_at: datetime | None = Query(default=None, alias="from"),
    to_at: datetime | None = Query(default=None, alias="to"),
    node_id: str | None = Query(default=None, alias="nodeId"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if from_at and from_at.tzinfo is None or to_at and to_at.tzinfo is None:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "from and to must include a UTC offset."))
    if from_at and to_at and to_at < from_at:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "to must not precede from."))

    query = select(PlanningSchedule).where(PlanningSchedule.owner_id == user.id)
    if node_id:
        query = query.where(PlanningSchedule.node_id == node_id)
    if from_at or to_at:
        instant_match = and_(
            or_(PlanningSchedule.planned_start_at.is_not(None), PlanningSchedule.planned_end_at.is_not(None)),
            or_(PlanningSchedule.planned_start_at.is_(None), to_at is None or PlanningSchedule.planned_start_at <= to_at),
            or_(PlanningSchedule.planned_end_at.is_(None), from_at is None or PlanningSchedule.planned_end_at >= from_at),
            PlanningSchedule.planned_start_date.is_(None),
            PlanningSchedule.planned_end_date.is_(None),
        )
        date_match = and_(
            or_(PlanningSchedule.planned_start_date.is_not(None), PlanningSchedule.planned_end_date.is_not(None)),
            or_(PlanningSchedule.planned_start_date.is_(None), to_at is None or PlanningSchedule.planned_start_date <= to_at.date()),
            or_(PlanningSchedule.planned_end_date.is_(None), from_at is None or PlanningSchedule.planned_end_date >= from_at.date()),
            PlanningSchedule.planned_start_at.is_(None),
            PlanningSchedule.planned_end_at.is_(None),
        )
        deadline_match = and_(
            PlanningSchedule.deadline_at.is_not(None),
            PlanningSchedule.deadline_at >= from_at if from_at else PlanningSchedule.deadline_at.is_not(None),
            PlanningSchedule.deadline_at <= to_at if to_at else PlanningSchedule.deadline_at.is_not(None),
        )
        query = query.where(or_(instant_match, date_match, deadline_match))
    rows = await db.scalars(query.order_by(PlanningSchedule.created_at.desc()))
    return success({"schedules": [schedule_data(row) for row in rows]})


@router.post("/schedules")
async def create_schedule(
    payload: ScheduleCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    if payload.schedule_kind != "availability":
        try:
            await get_schedulable_node(db, user.id, payload.node_id)
        except LookupError as exc:
            raise HTTPException(404, detail=("NOT_FOUND", str(exc))) from None
        except ValueError as exc:
            raise HTTPException(400, detail=("INVALID_SCHEDULE_TARGET", str(exc))) from None

    normalized = json.dumps(payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    request_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    existing = await db.scalar(select(PlanningSchedule).where(
        PlanningSchedule.owner_id == user.id,
        PlanningSchedule.idempotency_key == idempotency_key,
    ))
    if existing is not None:
        if existing.request_hash != request_hash:
            raise HTTPException(409, detail=("IDEMPOTENCY_KEY_REUSED", "Idempotency-Key was already used with a different request."))
        return success({"schedule": schedule_data(existing)})

    now = utc_now()
    item = PlanningSchedule(
        id=str(uuid4()), owner_id=user.id, **payload.model_dump(),
        idempotency_key=idempotency_key, request_hash=request_hash,
        created_at=now, updated_at=now,
    )
    db.add(item)
    await record_event(
        db,
        owner_id=user.id,
        event_type="availability_created" if item.schedule_kind == "availability" else "scheduled",
        entity_type="planning_schedule",
        entity_id=item.id,
        node_id=item.node_id,
        occurred_at=now,
        metadata={"scheduleKind": item.schedule_kind},
        idempotency_key=f"planning:schedule:create:{item.id}",
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await db.scalar(select(PlanningSchedule).where(
            PlanningSchedule.owner_id == user.id,
            PlanningSchedule.idempotency_key == idempotency_key,
        ))
        if existing is None:
            raise
        if existing.request_hash != request_hash:
            raise HTTPException(409, detail=("IDEMPOTENCY_KEY_REUSED", "Idempotency-Key was already used with a different request."))
        return success({"schedule": schedule_data(existing)})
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
    event_type = (
        "availability_cancelled" if item.schedule_kind == "availability" and item.status == "cancelled"
        else "schedule_cancelled" if item.status == "cancelled"
        else "availability_updated" if item.schedule_kind == "availability"
        else "deadline_changed" if "deadline_at" in changes
        else "rescheduled" if set(changes).intersection({
            "planned_start_at", "planned_end_at", "planned_start_date", "planned_end_date"
        })
        else "schedule_updated"
    )
    await record_event(
        db,
        owner_id=user.id,
        event_type=event_type,
        entity_type="planning_schedule",
        entity_id=item.id,
        node_id=item.node_id,
        occurred_at=item.updated_at,
        metadata={"changedFields": sorted(changes), "status": item.status},
    )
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
    await record_event(
        db,
        owner_id=user.id,
        event_type="availability_cancelled" if item.schedule_kind == "availability" else "schedule_cancelled",
        entity_type="planning_schedule",
        entity_id=item.id,
        node_id=item.node_id,
        occurred_at=item.updated_at,
        metadata={"scheduleKind": item.schedule_kind},
    )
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

    from_at = from_at.astimezone(timezone.utc)
    to_at = to_at.astimezone(timezone.utc)
    instant_window = and_(
        or_(PlanningSchedule.planned_start_at.is_not(None), PlanningSchedule.planned_end_at.is_not(None)),
        or_(PlanningSchedule.planned_start_at.is_(None), PlanningSchedule.planned_start_at <= to_at),
        or_(PlanningSchedule.planned_end_at.is_(None), PlanningSchedule.planned_end_at >= from_at),
        PlanningSchedule.planned_start_date.is_(None),
        PlanningSchedule.planned_end_date.is_(None),
    )
    date_window = and_(
        or_(PlanningSchedule.planned_start_date.is_not(None), PlanningSchedule.planned_end_date.is_not(None)),
        or_(PlanningSchedule.planned_start_date.is_(None), PlanningSchedule.planned_start_date <= to_at.date() + timedelta(days=1)),
        or_(PlanningSchedule.planned_end_date.is_(None), PlanningSchedule.planned_end_date >= from_at.date() - timedelta(days=1)),
        PlanningSchedule.planned_start_at.is_(None),
        PlanningSchedule.planned_end_at.is_(None),
    )
    deadline_window = PlanningSchedule.deadline_at.between(from_at, to_at)
    query = select(PlanningSchedule).where(
        PlanningSchedule.owner_id == user.id,
        PlanningSchedule.status == "active",
        or_(instant_window, date_window, deadline_window),
    )
    scope_node_ids = None
    if scope_node_id:
        try:
            scope_node_ids = await get_scope_node_ids(db, user.id, scope_node_id)
        except LookupError as exc:
            raise HTTPException(404, detail=("NOT_FOUND", str(exc))) from None
        query = query.where(or_(PlanningSchedule.node_id.in_(scope_node_ids), PlanningSchedule.schedule_kind == "availability"))

    rows = list(await db.scalars(
        query.order_by(PlanningSchedule.planned_start_at, PlanningSchedule.planned_start_date)
    ))

    def overlaps_in_schedule_timezone(item: PlanningSchedule) -> bool:
        if item.planned_start_date is not None or item.planned_end_date is not None:
            local_from = from_at.astimezone(ZoneInfo(item.timezone)).date()
            local_to = to_at.astimezone(ZoneInfo(item.timezone)).date()
            period_match = (
                (item.planned_start_date is None or item.planned_start_date <= local_to)
                and (item.planned_end_date is None or item.planned_end_date >= local_from)
            )
        elif item.planned_start_at is not None or item.planned_end_at is not None:
            start = item.planned_start_at
            end = item.planned_end_at
            if start is not None and start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
            if end is not None and end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            period_match = (start is None or start <= to_at) and (end is None or end >= from_at)
        else:
            period_match = False
        deadline_match = item.deadline_at is not None and from_at <= (
            item.deadline_at.replace(tzinfo=timezone.utc) if item.deadline_at.tzinfo is None else item.deadline_at
        ) <= to_at
        return period_match or deadline_match

    rows = [row for row in rows if overlaps_in_schedule_timezone(row)]
    unscheduled = []
    if include_unscheduled:
        scheduled_node_ids = select(PlanningSchedule.node_id).where(
            PlanningSchedule.owner_id == user.id,
            PlanningSchedule.status == "active",
            PlanningSchedule.node_id.is_not(None),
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
        "from": iso(from_at),
        "to": iso(to_at),
        "schedules": [schedule_data(row) for row in rows],
        "unscheduledNodes": unscheduled,
    })
