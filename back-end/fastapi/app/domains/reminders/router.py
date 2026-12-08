"""Authenticated reminder and in-app notification endpoints."""
from datetime import timedelta
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_csrf
from app.domains.reminders.models import InAppNotification, Reminder, ReminderDelivery, ReminderRequest
from app.domains.reminders.schemas import ReminderCreate, ReminderPatch, ReminderSnooze
from app.domains.reminders.service import (
    IdempotencyKeyReuseError, as_utc, create_reminder, dismiss_reminder, list_notifications, list_reminders,
    mark_notification_read, notification_data, reminder_data, request_payload_hash, snooze_reminder, utc_now,
)
from app.models import User
from app.responses import success

router = APIRouter(prefix="/reminders", tags=["reminders"])


def translate_error(exc: Exception) -> HTTPException:
    if isinstance(exc, IdempotencyKeyReuseError):
        return HTTPException(409, detail=("IDEMPOTENCY_KEY_REUSED", str(exc)))
    if isinstance(exc, LookupError):
        return HTTPException(404, detail=("NOT_FOUND", str(exc)))
    if isinstance(exc, ValueError):
        return HTTPException(409, detail=("REMINDER_CONFLICT", str(exc)))
    return HTTPException(400, detail=("VALIDATION_ERROR", str(exc)))


@router.get("")
async def get_reminders(
    status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if status and status not in {"scheduled", "due", "delivered", "snoozed", "dismissed", "cancelled", "failed"}:
        raise HTTPException(400, detail=("VALIDATION_ERROR", "Unsupported reminder status."))
    rows = await list_reminders(db, user.id, status)
    return success({"reminders": [reminder_data(reminder, notification) for reminder, notification in rows]})


@router.post("")
async def post_reminder(
    payload: ReminderCreate,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    try:
        reminder = await create_reminder(
            db, user.id, payload.model_dump(),
            request_key=idempotency_key,
            request_hash=request_payload_hash(payload.model_dump(mode="json")),
        )
        await db.commit()
        await db.refresh(reminder)
    except (LookupError, ValueError) as exc:
        await db.rollback()
        raise translate_error(exc) from None
    return success({"reminder": reminder_data(reminder)}, status_code=201)


@router.patch("/{reminder_id}")
async def patch_reminder(
    reminder_id: str,
    payload: ReminderPatch,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    reminder = await db.scalar(select(Reminder).where(
        Reminder.id == reminder_id, Reminder.owner_id == user.id
    ).with_for_update())
    if reminder is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Reminder not found."))
    changes = payload.model_dump(exclude_unset=True)
    if reminder.status in {"dismissed", "cancelled", "failed"}:
        raise HTTPException(409, detail=("REMINDER_CLOSED", "A closed reminder cannot be changed."))
    if changes.get("status") == "scheduled" and reminder.status == "delivered" and "fire_at" not in changes:
        raise HTTPException(409, detail=("REMINDER_CLOSED", "A delivered reminder needs a new fireAt to be scheduled again."))
    if "fire_at" in changes:
        reminder.fire_at = as_utc(changes["fire_at"])
        reminder.snoozed_until = None
        reminder.delivery_revision += 1
        reminder.status = "scheduled"
    if "status" in changes:
        reminder.status = changes["status"]
    reminder.updated_at = utc_now()
    await db.commit()
    await db.refresh(reminder)
    return success({"reminder": reminder_data(reminder)})


@router.post("/{reminder_id}/snooze")
async def post_snooze(
    reminder_id: str,
    payload: ReminderSnooze,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    now = utc_now()
    until = payload.snooze_until or (now + timedelta(seconds=payload.duration_seconds))
    try:
        reminder = await snooze_reminder(
            db, user.id, reminder_id, until, now,
            idempotency_key=idempotency_key,
            request_hash=request_payload_hash({
                "reminder_id": reminder_id,
                "payload": payload.model_dump(mode="json"),
            }),
        )
        await db.commit()
        await db.refresh(reminder)
    except (LookupError, ValueError) as exc:
        await db.rollback()
        raise translate_error(exc) from None
    return success({"reminder": reminder_data(reminder)})


@router.post("/{reminder_id}/dismiss")
async def post_dismiss(
    reminder_id: str,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    try:
        reminder = await dismiss_reminder(db, user.id, reminder_id)
        await db.commit()
        await db.refresh(reminder)
    except (LookupError, ValueError) as exc:
        await db.rollback()
        raise translate_error(exc) from None
    return success({"reminder": reminder_data(reminder)})


@router.delete("/{reminder_id}")
async def delete_reminder(
    reminder_id: str,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    reminder = await db.scalar(select(Reminder).where(
        Reminder.id == reminder_id, Reminder.owner_id == user.id
    ).with_for_update())
    if reminder is None:
        raise HTTPException(404, detail=("NOT_FOUND", "Reminder not found."))
    # Delete dependent rows explicitly so deletion is deterministic across DB FK settings.
    await db.execute(
        delete(InAppNotification).where(
            InAppNotification.reminder_id == reminder.id,
            InAppNotification.owner_id == user.id,
        )
    )
    await db.execute(
        delete(ReminderDelivery).where(
            ReminderDelivery.reminder_id == reminder.id,
            ReminderDelivery.owner_id == user.id,
        )
    )
    await db.execute(
        delete(ReminderRequest).where(
            ReminderRequest.reminder_id == reminder.id,
            ReminderRequest.owner_id == user.id,
        )
    )
    await db.delete(reminder)
    await db.commit()
    return success({"deleted": True, "id": reminder_id})


@router.get("/notifications")
async def get_notifications(
    unread_only: bool = Query(default=False, alias="unreadOnly"),
    limit: int = Query(default=100, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await list_notifications(db, user.id, unread_only, limit)
    return success({"notifications": [notification_data(row) for row in rows]})


@router.post("/notifications/{notification_id}/read")
async def read_notification(
    notification_id: str,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
):
    try:
        notification = await mark_notification_read(db, user.id, notification_id)
        await db.commit()
        await db.refresh(notification)
    except LookupError as exc:
        await db.rollback()
        raise translate_error(exc) from None
    return success({"notification": notification_data(notification)})
