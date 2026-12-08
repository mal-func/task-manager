"""Reminder use cases and worker-facing due processing."""
import hashlib
import json
from datetime import datetime, time, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.planning.models import PlanningSchedule
from app.domains.recurrence.models import RecurrenceRule, TaskOccurrence
from app.domains.recurrence.service import local_wall_time
from app.domains.reminders.models import InAppNotification, Reminder, ReminderDelivery, ReminderRequest
from app.domains.reminders.providers import InAppReminderProvider, ReminderProvider
from app.models import MemoryNode

TERMINAL_OCCURRENCE_STATES = frozenset({"completed", "skipped", "dismissed", "rescheduled", "cancelled"})
MAX_DELIVERY_ATTEMPTS = 8

class IdempotencyKeyReuseError(ValueError):
    """Raised when an owner reuses a request key for a different operation or payload."""


def request_payload_hash(values: dict) -> str:
    """Hash normalized request data; callers include path identity when the target is part of the command."""
    encoded = json.dumps(values, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


async def _replay_request(
    db: AsyncSession,
    owner_id: str,
    key: str,
    operation: str,
    payload_hash: str,
    lock_existing: bool = False,
) -> Reminder | None:
    statement = select(ReminderRequest).where(
        ReminderRequest.owner_id == owner_id,
        ReminderRequest.idempotency_key == key,
    )
    if lock_existing:
        statement = statement.with_for_update()
    request = await db.scalar(statement)
    if request is None:
        return None
    if request.operation != operation or request.request_hash != payload_hash:
        raise IdempotencyKeyReuseError(
            "IDEMPOTENCY_KEY_REUSED: the key was already used with a different operation or payload."
        )
    reminder_statement = select(Reminder).where(
        Reminder.id == request.reminder_id, Reminder.owner_id == owner_id
    )
    if lock_existing:
        reminder_statement = reminder_statement.with_for_update()
    reminder = await db.scalar(reminder_statement)
    if reminder is None:
        raise LookupError("The reminder associated with this idempotency key no longer exists.")
    return reminder



def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def reminder_data(reminder: Reminder, notification: InAppNotification | None = None) -> dict:
    return {
        "id": reminder.id,
        "occurrenceId": reminder.occurrence_id,
        "scheduleId": reminder.schedule_id,
        "fireAt": as_utc(reminder.fire_at).isoformat().replace("+00:00", "Z"),
        "status": reminder.status,
        "snoozedUntil": (
            as_utc(reminder.snoozed_until).isoformat().replace("+00:00", "Z")
            if reminder.snoozed_until else None
        ),
        "deliveryChannel": reminder.delivery_channel,
        "notification": notification_data(notification) if notification else None,
        "createdAt": as_utc(reminder.created_at).isoformat().replace("+00:00", "Z") if reminder.created_at else None,
    }


def notification_data(notification: InAppNotification) -> dict:
    return {
        "id": notification.id,
        "reminderId": notification.reminder_id,
        "title": notification.title,
        "body": notification.body,
        "data": notification.data or {},
        "createdAt": as_utc(notification.created_at).isoformat().replace("+00:00", "Z"),
        "readAt": as_utc(notification.read_at).isoformat().replace("+00:00", "Z") if notification.read_at else None,
        "dismissedAt": as_utc(notification.dismissed_at).isoformat().replace("+00:00", "Z") if notification.dismissed_at else None,
    }


async def _target_payload(
    db: AsyncSession, owner_id: str, occurrence_id: str | None, schedule_id: str | None
) -> tuple[datetime | None, str, dict]:
    if occurrence_id:
        occurrence = await db.scalar(select(TaskOccurrence).where(
            TaskOccurrence.id == occurrence_id, TaskOccurrence.owner_id == owner_id
        ))
        if occurrence is None:
            raise LookupError("Scheduled occurrence not found.")
        if occurrence.status in TERMINAL_OCCURRENCE_STATES:
            raise ValueError("A closed occurrence cannot receive a reminder.")
        node = await db.scalar(select(MemoryNode).where(
            MemoryNode.id == occurrence.node_id, MemoryNode.owner_id == owner_id
        ))
        if node is None:
            raise LookupError("Occurrence task not found.")
        scheduled = as_utc(occurrence.scheduled_start_at) if occurrence.scheduled_start_at else None
        rule = None
        if occurrence.recurrence_rule_id:
            rule = await db.scalar(select(RecurrenceRule).where(
                RecurrenceRule.id == occurrence.recurrence_rule_id,
                RecurrenceRule.owner_id == owner_id,
            ))
        if scheduled is None and occurrence.scheduled_date and rule and rule.local_time:
            scheduled = local_wall_time(
                occurrence.scheduled_date, time.fromisoformat(rule.local_time), rule.timezone
            )
        return scheduled, node.title, {
            "nodeId": node.id, "nodeTitle": node.title, "occurrenceId": occurrence.id,
            "scheduledDate": occurrence.scheduled_date.isoformat() if occurrence.scheduled_date else None,
            "scheduledStartAt": as_utc(occurrence.scheduled_start_at).isoformat() if occurrence.scheduled_start_at else None,
            "scheduledEndAt": as_utc(occurrence.scheduled_end_at).isoformat() if occurrence.scheduled_end_at else None,
            "status": occurrence.status,
            "durationSeconds": rule.duration_seconds if rule else None,
        }
    schedule = await db.scalar(select(PlanningSchedule).where(
        PlanningSchedule.id == schedule_id, PlanningSchedule.owner_id == owner_id
    ))
    if schedule is None:
        raise LookupError("Planning schedule not found.")
    if schedule.status != "active":
        raise ValueError("A cancelled or superseded schedule cannot receive a reminder.")
    if schedule.schedule_kind == "availability":
        raise ValueError("Availability windows cannot receive reminders.")
    node = await db.scalar(select(MemoryNode).where(
        MemoryNode.id == schedule.node_id, MemoryNode.owner_id == owner_id
    ))
    if node is None:
        raise LookupError("Scheduled task not found.")
    scheduled_value = schedule.planned_start_at or schedule.deadline_at
    scheduled = as_utc(scheduled_value) if scheduled_value else None
    return scheduled, node.title, {
        "nodeId": node.id, "nodeTitle": node.title, "scheduleId": schedule.id,
        "plannedStartAt": as_utc(schedule.planned_start_at).isoformat() if schedule.planned_start_at else None,
        "plannedEndAt": as_utc(schedule.planned_end_at).isoformat() if schedule.planned_end_at else None,
        "deadlineAt": as_utc(schedule.deadline_at).isoformat() if schedule.deadline_at else None,
        "status": "scheduled", "durationSeconds": schedule.target_duration_seconds,
    }


async def create_reminder(
    db: AsyncSession,
    owner_id: str,
    values: dict,
    now: datetime | None = None,
    request_key: str | None = None,
    request_hash: str | None = None,
) -> Reminder:
    now = as_utc(now or utc_now())
    occurrence_id = values.get("occurrence_id")
    schedule_id = values.get("schedule_id")
    if (occurrence_id is None) == (schedule_id is None):
        raise ValueError("A reminder must reference exactly one occurrence or schedule.")

    # HTTP requests use the durable request ledger. The legacy resource key remains
    # available for internal occurrence materialization and direct service callers.
    key = request_key or values.get("idempotency_key")
    if request_key:
        if not request_hash:
            raise ValueError("A request hash is required with Idempotency-Key.")
        existing = await _replay_request(db, owner_id, request_key, "create", request_hash)
        if existing:
            return existing
    elif key:
        existing = await db.scalar(select(Reminder).where(
            Reminder.owner_id == owner_id, Reminder.idempotency_key == key
        ))
        if existing:
            return existing

    scheduled_at, _title, _data = await _target_payload(db, owner_id, occurrence_id, schedule_id)
    fire_at = values.get("fire_at")
    if fire_at is None:
        if scheduled_at is None:
            raise ValueError("An offset reminder requires a scheduled start or deadline instant.")
        fire_at = scheduled_at - timedelta(seconds=values["offset_seconds"])
    fire_at = as_utc(fire_at)
    reminder = Reminder(
        id=str(uuid4()), owner_id=owner_id, occurrence_id=occurrence_id, schedule_id=schedule_id,
        fire_at=fire_at, status="scheduled", delivery_channel=values.get("delivery_channel", "in_app"),
        idempotency_key=key, delivery_revision=0, created_at=now, updated_at=now,
    )
    try:
        async with db.begin_nested():
            db.add(reminder)
            await db.flush()
            if request_key:
                db.add(ReminderRequest(
                    owner_id=owner_id,
                    reminder_id=reminder.id,
                    idempotency_key=request_key,
                    operation="create",
                    request_hash=request_hash,
                    created_at=now,
                ))
                await db.flush()
    except IntegrityError:
        if request_key:
            existing = await _replay_request(
                db, owner_id, request_key, "create", request_hash, lock_existing=True
            )
            if existing:
                return existing
        if key:
            existing = await db.scalar(select(Reminder).where(
                Reminder.owner_id == owner_id, Reminder.idempotency_key == key
            ).with_for_update())
            if existing:
                if request_key:
                    raise IdempotencyKeyReuseError(
                        "IDEMPOTENCY_KEY_REUSED: the key conflicts with an internal reminder identity."
                    )
                return existing
        raise
    return reminder

async def sync_occurrence_reminders(
    db: AsyncSession, owner_id: str | None = None, now: datetime | None = None
) -> int:
    """Materialize reminder definitions from already-generated occurrences; never generates occurrences."""
    query = (
        select(TaskOccurrence, RecurrenceRule)
        .join(RecurrenceRule, TaskOccurrence.recurrence_rule_id == RecurrenceRule.id)
        .where(
            RecurrenceRule.reminder_offset_seconds.is_not(None),
            TaskOccurrence.status.not_in(TERMINAL_OCCURRENCE_STATES),
        )
    )
    if owner_id:
        query = query.where(TaskOccurrence.owner_id == owner_id, RecurrenceRule.owner_id == owner_id)
    rows = (await db.execute(query)).all()
    created = 0
    now = as_utc(now or utc_now())
    for occurrence, rule in rows:
        existing = await db.scalar(select(Reminder.id).where(
            Reminder.owner_id == occurrence.owner_id,
            Reminder.occurrence_id == occurrence.id,
        ).limit(1))
        if existing:
            continue
        scheduled_at = occurrence.scheduled_start_at
        if scheduled_at is None and occurrence.scheduled_date and rule.local_time:
            scheduled_at = local_wall_time(
                occurrence.scheduled_date, time.fromisoformat(rule.local_time), rule.timezone
            )
        if scheduled_at is None:
            # Date-only occurrences without a local time remain reminders-free until
            # a concrete fire instant is explicitly supplied.
            continue
        reminder = Reminder(
            id=str(uuid4()), owner_id=occurrence.owner_id, occurrence_id=occurrence.id,
            fire_at=as_utc(scheduled_at) - timedelta(seconds=rule.reminder_offset_seconds),
            status="scheduled", delivery_channel="in_app",
            idempotency_key=f"occurrence:{occurrence.id}:reminder",
            delivery_revision=0, created_at=now, updated_at=now,
        )
        try:
            async with db.begin_nested():
                db.add(reminder)
                await db.flush()
            created += 1
        except IntegrityError:
            # A parallel worker may have inserted the same occurrence reminder.
            continue
    return created


async def snooze_reminder(
    db: AsyncSession,
    owner_id: str,
    reminder_id: str,
    snooze_until: datetime,
    now: datetime | None = None,
    idempotency_key: str | None = None,
    request_hash: str | None = None,
) -> Reminder:
    now = as_utc(now or utc_now())
    until = as_utc(snooze_until).replace(microsecond=0)
    reminder = await db.scalar(select(Reminder).where(
        Reminder.id == reminder_id, Reminder.owner_id == owner_id
    ).with_for_update())
    if reminder is None:
        raise LookupError("Reminder not found.")

    if idempotency_key:
        if not request_hash:
            raise ValueError("A request hash is required with Idempotency-Key.")
        existing = await _replay_request(
            db, owner_id, idempotency_key, "snooze", request_hash
        )
        if existing:
            return existing

    if reminder.status in {"dismissed", "cancelled", "failed"}:
        raise ValueError("A dismissed, cancelled, or failed reminder cannot be snoozed.")
    if until <= now:
        raise ValueError("snoozeUntil must be in the future.")

    try:
        async with db.begin_nested():
            reminder.fire_at = until
            reminder.snoozed_until = until
            reminder.status = "snoozed"
            reminder.delivery_revision += 1
            reminder.updated_at = now
            if idempotency_key:
                db.add(ReminderRequest(
                    owner_id=owner_id,
                    reminder_id=reminder.id,
                    idempotency_key=idempotency_key,
                    operation="snooze",
                    request_hash=request_hash,
                    created_at=now,
                ))
            await db.flush()
    except IntegrityError:
        if idempotency_key:
            existing = await _replay_request(
                db, owner_id, idempotency_key, "snooze", request_hash, lock_existing=True
            )
            if existing:
                return existing
        raise
    return reminder

async def dismiss_reminder(
    db: AsyncSession, owner_id: str, reminder_id: str, now: datetime | None = None
) -> Reminder:
    now = as_utc(now or utc_now())
    reminder = await db.scalar(select(Reminder).where(
        Reminder.id == reminder_id, Reminder.owner_id == owner_id
    ).with_for_update())
    if reminder is None:
        raise LookupError("Reminder not found.")
    if reminder.status == "cancelled":
        raise ValueError("A cancelled reminder cannot be dismissed.")
    reminder.status = "dismissed"
    reminder.updated_at = now
    notifications = await db.scalars(select(InAppNotification).where(
        InAppNotification.owner_id == owner_id, InAppNotification.reminder_id == reminder.id,
        InAppNotification.dismissed_at.is_(None),
    ))
    for notification in notifications:
        notification.dismissed_at = now
    return reminder


async def list_reminders(
    db: AsyncSession, owner_id: str, status: str | None = None
) -> list[tuple[Reminder, InAppNotification | None]]:
    query = select(Reminder).where(Reminder.owner_id == owner_id)
    if status:
        query = query.where(Reminder.status == status)
    reminders = list(await db.scalars(query.order_by(Reminder.fire_at.asc())))
    result = []
    for reminder in reminders:
        notification = await db.scalar(select(InAppNotification).where(
            InAppNotification.owner_id == owner_id,
            InAppNotification.reminder_id == reminder.id,
        ).order_by(InAppNotification.created_at.desc()).limit(1))
        result.append((reminder, notification))
    return result


async def list_notifications(
    db: AsyncSession, owner_id: str, unread_only: bool = False, limit: int = 100
) -> list[InAppNotification]:
    query = select(InAppNotification).where(InAppNotification.owner_id == owner_id)
    if unread_only:
        query = query.where(InAppNotification.read_at.is_(None), InAppNotification.dismissed_at.is_(None))
    rows = await db.scalars(query.order_by(InAppNotification.created_at.desc()).limit(min(max(limit, 1), 200)))
    return list(rows)


async def mark_notification_read(
    db: AsyncSession, owner_id: str, notification_id: str, now: datetime | None = None
) -> InAppNotification:
    notification = await db.scalar(select(InAppNotification).where(
        InAppNotification.id == notification_id, InAppNotification.owner_id == owner_id
    ))
    if notification is None:
        raise LookupError("Notification not found.")
    if notification.read_at is None:
        notification.read_at = as_utc(now or utc_now())
    return notification


def _due_reminders_statement(provider: ReminderProvider, batch_size: int, now: datetime):
    """Build the due-row locking query; MySQL 8/InnoDB emits FOR UPDATE SKIP LOCKED."""
    return (
        select(Reminder)
        .where(
            Reminder.status.in_(["scheduled", "due", "snoozed"]),
            Reminder.fire_at <= as_utc(now),
            Reminder.delivery_channel == provider.channel,
        )
        .order_by(Reminder.fire_at.asc())
        .limit(min(max(batch_size, 1), 500))
        .with_for_update(skip_locked=True)
    )

def _delivery_payload(title: str, target: dict, reminder: Reminder) -> dict:
    return {
        "title": title,
        "body": "A scheduled task is due.",
        "data": {
            **target,
            "reminderId": reminder.id,
            "fireAt": as_utc(reminder.fire_at).isoformat().replace("+00:00", "Z"),
        },
    }


async def deliver_due_reminders(
    db: AsyncSession,
    provider: ReminderProvider | None = None,
    now: datetime | None = None,
    batch_size: int = 100,
) -> dict:
    """Deliver due reminders. Each delivery cycle has a stable idempotency key."""
    provider = provider or InAppReminderProvider()
    now = as_utc(now or utc_now())
    query = _due_reminders_statement(provider, batch_size, now)
    reminders = list(await db.scalars(query))
    delivered = failed = skipped = 0
    for reminder in reminders:
        reminder.status = "due"
        delivery_key = f"reminder:{reminder.id}:revision:{reminder.delivery_revision}"
        delivery = await db.scalar(select(ReminderDelivery).where(
            ReminderDelivery.delivery_key == delivery_key
        ))
        if delivery and delivery.status == "delivered":
            reminder.status = "delivered"
            skipped += 1
            continue
        if delivery and delivery.retry_after_at and as_utc(delivery.retry_after_at) > now:
            skipped += 1
            continue
        if delivery is None:
            delivery = ReminderDelivery(
                id=str(uuid4()), owner_id=reminder.owner_id, reminder_id=reminder.id,
                channel=provider.channel, delivery_key=delivery_key, status="pending",
                attempts=0, payload={}, created_at=now,
            )
            db.add(delivery)
            await db.flush()
        try:
            _scheduled, title, target = await _target_payload(
                db, reminder.owner_id, reminder.occurrence_id, reminder.schedule_id
            )
        except (LookupError, ValueError):
            # The target may have been removed or closed since the reminder was created.
            reminder.status = "cancelled"
            reminder.updated_at = now
            skipped += 1
            continue
        if reminder.occurrence_id and reminder.idempotency_key == f"occurrence:{reminder.occurrence_id}:reminder" and _scheduled is not None:
            rule = await db.scalar(select(RecurrenceRule).where(
                RecurrenceRule.id == (await db.scalar(select(TaskOccurrence.recurrence_rule_id).where(
                    TaskOccurrence.id == reminder.occurrence_id
                ))),
                RecurrenceRule.owner_id == reminder.owner_id,
            ))
            if rule and rule.reminder_offset_seconds is not None:
                recalculated_fire_at = as_utc(_scheduled) - timedelta(seconds=rule.reminder_offset_seconds)
                if recalculated_fire_at != as_utc(reminder.fire_at):
                    # A planning edit moved the generated occurrence. Invalidate the
                    # old delivery cycle and let the next pass deliver at the new instant.
                    reminder.fire_at = recalculated_fire_at
                    reminder.delivery_revision += 1
                    reminder.status = "scheduled"
                    reminder.updated_at = now
                    skipped += 1
                    continue
        if delivery.attempts >= MAX_DELIVERY_ATTEMPTS:
            delivery.status = "failed"
            delivery.retry_after_at = None
            delivery.error_code = delivery.error_code or "RetryLimitExceeded"
            reminder.status = "failed"
            reminder.updated_at = now
            skipped += 1
            continue
        payload = _delivery_payload(title, target, reminder)
        delivery.payload = payload
        delivery.attempts += 1
        delivery.last_attempt_at = now
        try:
            receipt = await provider.deliver(db, reminder, delivery_key, payload, now)
            delivery.status = "delivered"
            delivery.delivered_at = as_utc(receipt.delivered_at)
            delivery.retry_after_at = None
            delivery.error_code = None
            reminder.status = "delivered"
            reminder.snoozed_until = None
            reminder.updated_at = now
            delivered += 1
        except Exception as exc:  # provider failures are retried by the next worker pass
            delivery.status = "failed"
            delivery.error_code = type(exc).__name__[:100]
            if delivery.attempts >= MAX_DELIVERY_ATTEMPTS:
                delivery.retry_after_at = None
                reminder.status = "failed"
            else:
                delay = min(2 ** min(delivery.attempts, 11), 3600)
                delivery.retry_after_at = now + timedelta(seconds=delay)
                reminder.status = "due"
            failed += 1
    # Keep the complete selected batch locked until every selected row is finalized.
    # Committing inside this loop would release locks for the remaining batch rows.
    await db.commit()
    return {"examined": len(reminders), "delivered": delivered, "failed": failed, "skipped": skipped}


async def run_reminder_cycle(
    db: AsyncSession,
    provider: ReminderProvider | None = None,
    now: datetime | None = None,
    batch_size: int = 100,
) -> dict:
    """Worker entry point: sync recurrence-provided offsets, then deliver due reminders."""
    now = as_utc(now or utc_now())
    created = await sync_occurrence_reminders(db, now=now)
    if created:
        await db.commit()
    outcome = await deliver_due_reminders(db, provider=provider, now=now, batch_size=batch_size)
    outcome["definitions_created"] = created
    return outcome
