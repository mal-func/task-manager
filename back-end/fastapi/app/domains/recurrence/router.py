"""Recurrence rule and materialized occurrence API."""
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_csrf
from app.domains.events.recorder import record_event
from app.domains.recurrence.models import RecurrenceRule, TaskOccurrence
from app.domains.recurrence.schemas import OccurrencePatch, RecurrenceRuleCreate, RecurrenceRulePatch
from app.domains.recurrence.service import make_rescheduled_occurrence, mark_overdue, materialize_occurrences, occurrence_dates, occurrence_key_for, transition_occurrence_status
from app.models import MemoryNode, User
from app.responses import success

router = APIRouter(prefix="/recurrence", tags=["recurrence"])


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def rule_data(rule: RecurrenceRule) -> dict:
    return {
        "id": rule.id, "nodeId": rule.node_id, "frequency": rule.frequency,
        "interval": rule.interval, "byWeekday": rule.by_weekday,
        "localTime": rule.local_time, "timezone": rule.timezone,
        "startDate": rule.start_date.isoformat(),
        "endDate": rule.end_date.isoformat() if rule.end_date else None,
        "maxOccurrences": rule.max_occurrences, "durationSeconds": rule.duration_seconds,
        "reminderOffsetSeconds": rule.reminder_offset_seconds, "status": rule.status,
        "createdAt": iso(rule.created_at), "updatedAt": iso(rule.updated_at),
    }


def occurrence_data(item: TaskOccurrence) -> dict:
    return {
        "id": item.id, "recurrenceRuleId": item.recurrence_rule_id, "nodeId": item.node_id,
        "scheduleId": item.schedule_id, "occurrenceKey": item.occurrence_key,
        "scheduledDate": item.scheduled_date.isoformat() if item.scheduled_date else None,
        "scheduledStartAt": iso(item.scheduled_start_at), "scheduledEndAt": iso(item.scheduled_end_at),
        "deadlineAt": iso(item.deadline_at), "status": item.status,
        "completedAt": iso(item.completed_at), "rescheduledFromOccurrenceId": item.rescheduled_from_occurrence_id,
        "createdAt": iso(item.created_at), "updatedAt": iso(item.updated_at),
    }


async def owned_node(db: AsyncSession, owner_id: str, node_id: str) -> None:
    node = await db.scalar(select(MemoryNode).where(
        MemoryNode.id == node_id, MemoryNode.owner_id == owner_id
    ))
    if node is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Recurrence target not found."))
    if node.node_type not in {"life_area", "activity", "subject", "pursuit", "action", "task"}:
        raise HTTPException(400, detail=("INVALID_RECURRENCE_TARGET", "This node type cannot recur."))


@router.post("/rules")
async def create_rule(
    payload: RecurrenceRuleCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    await owned_node(db, user.id, payload.node_id)
    values = payload.model_dump()
    normalized = json.dumps(payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    request_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    existing = await db.scalar(select(RecurrenceRule).where(
        RecurrenceRule.owner_id == user.id,
        RecurrenceRule.idempotency_key == idempotency_key,
    ))
    if existing is not None:
        if existing.request_hash != request_hash:
            raise HTTPException(409, detail=("IDEMPOTENCY_KEY_REUSED", "Idempotency-Key was already used with a different request."))
        return success({"rule": rule_data(existing)})

    if values["local_time"] is not None:
        values["local_time"] = values["local_time"].isoformat(timespec="seconds")
    rule = RecurrenceRule(
        id=str(uuid4()), owner_id=user.id, status="active",
        idempotency_key=idempotency_key, request_hash=request_hash, **values,
    )
    db.add(rule)
    created_at = utc_now()
    await record_event(
        db,
        owner_id=user.id,
        event_type="recurrence_created",
        entity_type="recurrence_rule",
        entity_id=rule.id,
        node_id=rule.node_id,
        occurred_at=created_at,
        metadata={"frequency": rule.frequency, "timezone": rule.timezone},
        idempotency_key=f"recurrence:rule:create:{rule.id}",
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await db.scalar(select(RecurrenceRule).where(
            RecurrenceRule.owner_id == user.id,
            RecurrenceRule.idempotency_key == idempotency_key,
        ))
        if existing is None:
            raise
        if existing.request_hash != request_hash:
            raise HTTPException(409, detail=("IDEMPOTENCY_KEY_REUSED", "Idempotency-Key was already used with a different request."))
        return success({"rule": rule_data(existing)})
    await db.refresh(rule)
    return success({"rule": rule_data(rule)}, status_code=201)


@router.get("/rules")
async def list_rules(
    node_id: str | None = Query(default=None, alias="nodeId"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(RecurrenceRule).where(RecurrenceRule.owner_id == user.id)
    if node_id:
        query = query.where(RecurrenceRule.node_id == node_id)
    rows = await db.scalars(query.order_by(RecurrenceRule.created_at.desc()))
    return success({"rules": [rule_data(row) for row in rows]})


@router.patch("/rules/{rule_id}")
async def update_rule(
    rule_id: str,
    payload: RecurrenceRulePatch,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    rule = await db.scalar(select(RecurrenceRule).where(
        RecurrenceRule.id == rule_id, RecurrenceRule.owner_id == user.id
    ))
    if rule is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Recurrence rule not found."))
    changes = payload.model_dump(exclude_unset=True)
    if rule.status == "ended" and changes.get("status") in {"active", "paused"}:
        raise HTTPException(409, detail=("RULE_ENDED", "An ended recurrence rule cannot be resumed."))
    candidate = {
        "node_id": rule.node_id, "frequency": rule.frequency, "interval": rule.interval,
        "by_weekday": rule.by_weekday, "local_time": time.fromisoformat(rule.local_time) if rule.local_time else None,
        "timezone": rule.timezone, "start_date": rule.start_date, "end_date": rule.end_date,
        "max_occurrences": rule.max_occurrences, "duration_seconds": rule.duration_seconds,
        "reminder_offset_seconds": rule.reminder_offset_seconds,
    }
    candidate.update({key: value for key, value in changes.items() if key != "status"})
    try:
        validated = RecurrenceRuleCreate.model_validate(candidate)
    except Exception as exc:
        raise HTTPException(400, detail=("VALIDATION_ERROR", str(exc))) from None
    # Preserve completed and user-rescheduled history. Reconcile only future generated instances.
    now = utc_now()
    for key, value in validated.model_dump().items():
        if key == "local_time":
            value = value.isoformat(timespec="minutes") if value else None
        setattr(rule, key, value)
    if set(changes).difference({"status"}):
        future = await db.scalars(select(TaskOccurrence).where(
            TaskOccurrence.owner_id == user.id,
            TaskOccurrence.recurrence_rule_id == rule.id,
            TaskOccurrence.status.in_(["pending", "overdue"]),
            TaskOccurrence.rescheduled_from_occurrence_id.is_(None),
        ))
        for occurrence in future:
            day = occurrence.scheduled_date
            if day is None:
                continue
            if occurrence.scheduled_start_at is not None:
                scheduled = occurrence.scheduled_start_at
                if scheduled.tzinfo is None:
                    scheduled = scheduled.replace(tzinfo=timezone.utc)
                is_future = scheduled > now
            else:
                is_future = day >= now.astimezone(ZoneInfo(rule.timezone)).date()
            if is_future:
                still_matches = next(iter(occurrence_dates(rule, day, day)), None) is not None
                if not still_matches or occurrence.occurrence_key != occurrence_key_for(rule, day):
                    occurrence.status = "dismissed"
                    occurrence.updated_at = now
                    await record_event(
                        db,
                        owner_id=user.id,
                        event_type="occurrence_dismissed",
                        entity_type="task_occurrence",
                        entity_id=occurrence.id,
                        node_id=occurrence.node_id,
                        occurrence_id=occurrence.id,
                        occurred_at=now,
                        metadata={"reason": "recurrence_rule_modified"},
                    )
                elif occurrence.scheduled_start_at is not None:
                    occurrence_start = occurrence.scheduled_start_at
                    if occurrence_start.tzinfo is None:
                        occurrence_start = occurrence_start.replace(tzinfo=timezone.utc)
                    occurrence.scheduled_end_at = (
                        occurrence_start + timedelta(seconds=rule.duration_seconds)
                        if rule.duration_seconds else None
                    )
                    occurrence.updated_at = now
    if "status" in changes:
        rule.status = changes["status"]
    rule.updated_at = now
    await record_event(
        db,
        owner_id=user.id,
        event_type="recurrence_modified",
        entity_type="recurrence_rule",
        entity_id=rule.id,
        node_id=rule.node_id,
        occurred_at=now,
        metadata={"changedFields": sorted(changes), "status": rule.status},
    )
    await db.commit()
    await db.refresh(rule)
    return success({"rule": rule_data(rule)})


async def set_rule_status(rule_id: str, owner_id: str, status: str, db: AsyncSession):
    rule = await db.scalar(select(RecurrenceRule).where(
        RecurrenceRule.id == rule_id, RecurrenceRule.owner_id == owner_id
    ))
    if rule is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Recurrence rule not found."))
    if rule.status == "ended" and status != "ended":
        raise HTTPException(409, detail=("RULE_ENDED", "An ended recurrence rule cannot be resumed."))
    previous_status = rule.status
    rule.status = status
    rule.updated_at = utc_now()
    if previous_status != status:
        await record_event(
            db,
            owner_id=owner_id,
            event_type="recurrence_modified",
            entity_type="recurrence_rule",
            entity_id=rule.id,
            node_id=rule.node_id,
            occurred_at=rule.updated_at,
            metadata={"previousStatus": previous_status, "status": status},
        )
    await db.commit()
    await db.refresh(rule)
    return success({"rule": rule_data(rule)})


@router.post("/rules/{rule_id}/pause")
async def pause_rule(rule_id: str, user: User = Depends(get_current_user), _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    return await set_rule_status(rule_id, user.id, "paused", db)


@router.post("/rules/{rule_id}/resume")
async def resume_rule(rule_id: str, user: User = Depends(get_current_user), _csrf: None = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    return await set_rule_status(rule_id, user.id, "active", db)


@router.get("/occurrences")
async def list_occurrences(
    from_date: date = Query(alias="from"),
    to_date: date = Query(alias="to"),
    node_id: str | None = Query(default=None, alias="nodeId"),
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if to_date < from_date:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "to must not precede from."))
    rules_query = select(RecurrenceRule).where(
        RecurrenceRule.owner_id == user.id, RecurrenceRule.start_date <= to_date,
    )
    if node_id:
        rules_query = rules_query.where(RecurrenceRule.node_id == node_id)
    rules = list(await db.scalars(rules_query))
    created_occurrences = []
    for rule in rules:
        if rule.status == "active" and (rule.end_date is None or rule.end_date >= from_date):
            created_occurrences.extend(await materialize_occurrences(db, rule, from_date, to_date))
    try:
        await db.flush()
    except IntegrityError:
        # Another request materialized the same rule/date key first; the unique
        # constraint makes that race harmless, so reload the committed instances.
        await db.rollback()
        created_occurrences = []
        rules = list(await db.scalars(rules_query))
    generation_time = utc_now()
    for occurrence in created_occurrences:
        await record_event(
            db,
            owner_id=user.id,
            event_type="occurrence_generated",
            entity_type="task_occurrence",
            entity_id=occurrence.id,
            node_id=occurrence.node_id,
            occurrence_id=occurrence.id,
            occurred_at=generation_time,
            metadata={
                "recurrenceRuleId": occurrence.recurrence_rule_id,
                "occurrenceKey": occurrence.occurrence_key,
            },
            idempotency_key=f"recurrence:occurrence:generated:{occurrence.id}",
        )
    rows_query = select(TaskOccurrence).where(
        TaskOccurrence.owner_id == user.id,
        ((TaskOccurrence.scheduled_date >= from_date) & (TaskOccurrence.scheduled_date <= to_date))
        | ((TaskOccurrence.scheduled_start_at >= datetime.combine(from_date, time.min, tzinfo=timezone.utc))
           & (TaskOccurrence.scheduled_start_at < datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=timezone.utc))),
    )
    if node_id:
        rows_query = rows_query.where(TaskOccurrence.node_id == node_id)
    rows = list(await db.scalars(rows_query.order_by(TaskOccurrence.scheduled_date, TaskOccurrence.scheduled_start_at)))
    rule_map = {rule.id: rule for rule in rules}
    now = utc_now()
    for item in rows:
        rule = rule_map.get(item.recurrence_rule_id)
        previous_status = item.status
        if rule:
            mark_overdue(item, now, rule.timezone)
        if item.status != previous_status:
            await record_event(
                db,
                owner_id=user.id,
                event_type="occurrence_overdue",
                entity_type="task_occurrence",
                entity_id=item.id,
                node_id=item.node_id,
                occurrence_id=item.id,
                occurred_at=now,
                metadata={"previousStatus": previous_status, "status": item.status},
                idempotency_key=f"recurrence:occurrence:overdue:{item.id}",
            )
    if status:
        rows = [item for item in rows if item.status == status]
    await db.commit()
    return success({"occurrences": [occurrence_data(item) for item in rows]})


@router.patch("/occurrences/{occurrence_id}")
async def update_occurrence(
    occurrence_id: str,
    payload: OccurrencePatch,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    item = await db.scalar(select(TaskOccurrence).where(
        TaskOccurrence.id == occurrence_id, TaskOccurrence.owner_id == user.id
    ))
    if item is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Occurrence not found."))
    changes = payload.model_dump(exclude_unset=True)
    reschedule_fields = {"scheduled_date", "scheduled_start_at", "scheduled_end_at", "deadline_at"}
    if reschedule_fields.intersection(changes):
        reschedule_changes = dict(changes)
        if item.scheduled_start_at is not None and "scheduled_date" in changes and "scheduled_start_at" not in changes:
            raise HTTPException(400, detail=("VALIDATION_ERROR", "Timed occurrences must be rescheduled with scheduledStartAt."))
        if "scheduled_start_at" in changes:
            new_start = changes["scheduled_start_at"]
            rule = await db.scalar(select(RecurrenceRule).where(
                RecurrenceRule.id == item.recurrence_rule_id,
                RecurrenceRule.owner_id == user.id,
            )) if item.recurrence_rule_id else None
            local_day = new_start.astimezone(ZoneInfo(rule.timezone)).date() if rule else new_start.date()
            if "scheduled_date" in changes and changes["scheduled_date"] != local_day:
                raise HTTPException(400, detail=("VALIDATION_ERROR", "scheduledDate must match scheduledStartAt in the rule timezone."))
            reschedule_changes["scheduled_date"] = local_day
            if "scheduled_end_at" not in changes and item.scheduled_start_at and item.scheduled_end_at:
                old_start = item.scheduled_start_at
                old_end = item.scheduled_end_at
                if old_start.tzinfo is None:
                    old_start = old_start.replace(tzinfo=timezone.utc)
                if old_end.tzinfo is None:
                    old_end = old_end.replace(tzinfo=timezone.utc)
                reschedule_changes["scheduled_end_at"] = new_start + (old_end - old_start)
        new_start = reschedule_changes.get("scheduled_start_at", item.scheduled_start_at)
        new_end = reschedule_changes.get("scheduled_end_at", item.scheduled_end_at)
        if new_start is not None and new_end is not None:
            if new_start.tzinfo is None:
                new_start = new_start.replace(tzinfo=timezone.utc)
            if new_end.tzinfo is None:
                new_end = new_end.replace(tzinfo=timezone.utc)
            if new_end < new_start:
                raise HTTPException(400, detail=("VALIDATION_ERROR", "scheduledEndAt cannot precede scheduledStartAt."))
        try:
            replacement = make_rescheduled_occurrence(item, **reschedule_changes)
        except ValueError as exc:
            raise HTTPException(409, detail=("OCCURRENCE_CLOSED", str(exc))) from None
        item.updated_at = utc_now()
        db.add(replacement)
        await db.flush()
        await record_event(
            db,
            owner_id=user.id,
            event_type="occurrence_rescheduled",
            entity_type="task_occurrence",
            entity_id=item.id,
            node_id=item.node_id,
            occurrence_id=item.id,
            occurred_at=item.updated_at,
            metadata={"replacementOccurrenceId": replacement.id},
        )
        await record_event(
            db,
            owner_id=user.id,
            event_type="occurrence_rescheduled",
            entity_type="task_occurrence",
            entity_id=replacement.id,
            node_id=replacement.node_id,
            occurrence_id=replacement.id,
            occurred_at=item.updated_at,
            metadata={"rescheduledFromOccurrenceId": item.id},
        )
        await db.commit()
        await db.refresh(replacement)
        return success({"occurrence": occurrence_data(replacement), "rescheduledFromOccurrenceId": item.id})
    previous_status = item.status
    now = utc_now()
    if "status" in changes:
        try:
            transition_occurrence_status(item, changes["status"], now)
        except ValueError as exc:
            raise HTTPException(409, detail=("OCCURRENCE_CLOSED", str(exc))) from None
    item.updated_at = now
    if item.status != previous_status:
        event_type = {
            "in_progress": "occurrence_started",
            "completed": "occurrence_completed",
            "skipped": "occurrence_skipped",
            "dismissed": "occurrence_dismissed",
        }.get(item.status, "occurrence_updated")
        await record_event(
            db,
            owner_id=user.id,
            event_type=event_type,
            entity_type="task_occurrence",
            entity_id=item.id,
            node_id=item.node_id,
            occurrence_id=item.id,
            occurred_at=now,
            metadata={"previousStatus": previous_status, "status": item.status},
        )
    await db.commit()
    await db.refresh(item)
    return success({"occurrence": occurrence_data(item)})
