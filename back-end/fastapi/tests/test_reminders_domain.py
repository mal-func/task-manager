import json
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.dialects import mysql
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.domains.planning.models import PlanningSchedule  # noqa: F401
from app.domains.recurrence.models import RecurrenceRule, TaskOccurrence
from app.domains.reminders.models import InAppNotification, Reminder, ReminderDelivery, ReminderRequest
from app.domains.reminders.providers import InAppReminderProvider
from app.domains.reminders.schemas import ReminderCreate, ReminderSnooze
from app.domains.reminders.router import (delete_reminder as delete_reminder_endpoint, patch_reminder as patch_reminder_endpoint, post_reminder, post_snooze)
from app.domains.reminders.schemas import ReminderPatch
from app.domains.reminders.service import (
    _due_reminders_statement, _target_payload, create_reminder, deliver_due_reminders,
    dismiss_reminder, IdempotencyKeyReuseError, request_payload_hash, snooze_reminder, sync_occurrence_reminders,
)
from app.models import MemoryNode, User


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        yield db
    await engine.dispose()


async def seed_user_and_task(db, owner_id="owner", node_id="node"):
    user = User(
        id=owner_id, email=f"{owner_id}@example.com", name=owner_id, password_hash="hash"
    )
    node = MemoryNode(
        id=node_id, owner_id=owner_id, node_type="task", title="Read chapter",
        properties={}, status="active",
    )
    db.add_all([user, node])
    await db.flush()
    return user, node


async def seed_occurrence(db, owner_id="owner", node_id="node", occurrence_id="occurrence"):
    start = datetime(2026, 12, 7, 10, tzinfo=timezone.utc)
    rule = RecurrenceRule(
        id=f"rule-{occurrence_id}", owner_id=owner_id, node_id=node_id,
        frequency="daily", interval=1, timezone="Asia/Kolkata",
        start_date=start.date(), local_time="15:30", reminder_offset_seconds=600,
        status="active",
    )
    occurrence = TaskOccurrence(
        id=occurrence_id, owner_id=owner_id, recurrence_rule_id=rule.id,
        node_id=node_id, occurrence_key=f"key-{occurrence_id}",
        scheduled_date=start.date(), scheduled_start_at=start,
        status="pending",
    )
    db.add_all([rule, occurrence])
    await db.flush()
    return rule, occurrence, start


def test_reminder_create_requires_exactly_one_target_and_fire_strategy():
    target = "12345678-1234-5678-1234-567812345678"
    with pytest.raises(ValidationError):
        ReminderCreate.model_validate({
            "occurrenceId": target,
            "scheduleId": target,
            "fireAt": "2026-12-07T10:00:00Z",
        })
    with pytest.raises(ValidationError):
        ReminderCreate.model_validate({
            "occurrenceId": target,
            "fireAt": "2026-12-07T10:00:00",
        })
    with pytest.raises(ValidationError):
        ReminderCreate.model_validate({
            "occurrenceId": target,
            "fireAt": "2026-12-07T10:00:00Z",
            "offsetSeconds": 300,
        })


def test_snooze_requires_one_future_time_representation():
    with pytest.raises(ValidationError):
        ReminderSnooze.model_validate({"durationSeconds": 120, "snoozeUntil": "2026-12-08T10:00:00Z"})
    with pytest.raises(ValidationError):
        ReminderSnooze.model_validate({"snoozeUntil": "2026-12-08T10:00:00"})


@pytest.mark.asyncio
async def test_availability_windows_cannot_be_reminder_targets(db_session):
    await seed_user_and_task(db_session)
    schedule = PlanningSchedule(
        id="availability",
        owner_id="owner",
        node_id=None,
        schedule_kind="availability",
        planned_start_at=datetime(2026, 12, 8, 9, tzinfo=timezone.utc),
        planned_end_at=datetime(2026, 12, 8, 17, tzinfo=timezone.utc),
        timezone="UTC",
        status="active",
    )
    db_session.add(schedule)
    await db_session.flush()
    with pytest.raises(ValueError, match="Availability windows"):
        await _target_payload(db_session, "owner", None, schedule.id)


@pytest.mark.asyncio
async def test_create_reminder_uses_occurrence_offset_and_is_idempotent(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    values = {
        "occurrence_id": occurrence.id,
        "offset_seconds": 600,
        "timezone": "Asia/Kolkata",
        "delivery_channel": "in_app",
        "idempotency_key": "create-once",
    }
    first = await create_reminder(db_session, "owner", values)
    second = await create_reminder(db_session, "owner", values)
    assert first.id == second.id
    assert first.fire_at == start - timedelta(seconds=600)
    assert await db_session.scalar(select(func.count()).select_from(Reminder)) == 1


@pytest.mark.asyncio
async def test_create_reminder_rejects_cross_user_occurrence(db_session):
    await seed_user_and_task(db_session, "owner", "node")
    await seed_user_and_task(db_session, "other", "other-node")
    await seed_occurrence(db_session)
    with pytest.raises(LookupError):
        await create_reminder(db_session, "other", {
            "occurrence_id": "occurrence", "fire_at": datetime.now(timezone.utc),
        })


@pytest.mark.asyncio
async def test_worker_syncs_only_existing_occurrences_and_is_idempotent(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    occurrence_id = occurrence.id
    now = start - timedelta(minutes=5)
    created = await sync_occurrence_reminders(db_session, now=now)
    again = await sync_occurrence_reminders(db_session, now=now)
    assert created == 1
    assert again == 0
    db_session.expire_all()
    reminder = await db_session.scalar(select(Reminder))
    assert reminder.occurrence_id == occurrence_id
    assert reminder.fire_at == start - timedelta(minutes=10)
    assert reminder.fire_at.tzinfo == timezone.utc
    assert await db_session.scalar(select(func.count()).select_from(Reminder)) == 1


@pytest.mark.asyncio
async def test_due_delivery_persists_one_notification_and_is_retry_idempotent(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    await db_session.commit()

    first = await deliver_due_reminders(db_session, now=start, provider=InAppReminderProvider())
    second = await deliver_due_reminders(db_session, now=start + timedelta(seconds=5), provider=InAppReminderProvider())
    assert first["delivered"] == 1
    assert second["examined"] == 0
    assert reminder.status == "delivered"
    assert await db_session.scalar(select(func.count()).select_from(InAppNotification)) == 1
    assert await db_session.scalar(select(func.count()).select_from(ReminderDelivery)) == 1


@pytest.mark.asyncio
async def test_snooze_creates_a_new_delivery_cycle_without_duplicate_old_notification(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    await db_session.commit()
    await deliver_due_reminders(db_session, now=start)
    snooze_until = start + timedelta(minutes=15)
    await snooze_reminder(db_session, "owner", reminder.id, snooze_until, now=start)
    await db_session.commit()
    result = await deliver_due_reminders(db_session, now=snooze_until)
    assert result["delivered"] == 1
    assert reminder.status == "delivered"
    assert reminder.delivery_revision == 1
    assert await db_session.scalar(select(func.count()).select_from(InAppNotification)) == 2
    keys = set((await db_session.scalars(select(InAppNotification.delivery_key))).all())
    assert keys == {
        f"reminder:{reminder.id}:revision:0",
        f"reminder:{reminder.id}:revision:1",
    }


@pytest.mark.asyncio
async def test_failed_provider_delivery_retries_with_backoff(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    await db_session.commit()

    class FlakyProvider:
        channel = "in_app"

        def __init__(self):
            self.calls = 0
            self.delegate = InAppReminderProvider()

        async def deliver(self, db, reminder, delivery_key, payload, now):
            self.calls += 1
            if self.calls == 1:
                raise TimeoutError("temporary provider failure")
            return await self.delegate.deliver(db, reminder, delivery_key, payload, now)

    provider = FlakyProvider()
    failed = await deliver_due_reminders(db_session, provider=provider, now=start)
    delivery = await db_session.scalar(select(ReminderDelivery))
    assert failed["failed"] == 1
    assert delivery.status == "failed"
    assert delivery.attempts == 1
    assert reminder.status == "due"

    early = await deliver_due_reminders(
        db_session, provider=provider, now=start + timedelta(seconds=1)
    )
    assert early["skipped"] == 1
    assert provider.calls == 1

    retry_at = delivery.retry_after_at
    succeeded = await deliver_due_reminders(db_session, provider=provider, now=retry_at)
    assert succeeded["delivered"] == 1
    assert delivery.status == "delivered"
    assert delivery.attempts == 2
    assert await db_session.scalar(select(func.count()).select_from(InAppNotification)) == 1


@pytest.mark.asyncio
async def test_dismissal_is_terminal_and_dismisses_persisted_notification(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    await db_session.commit()
    await deliver_due_reminders(db_session, now=start)
    reminder_id = reminder.id
    await dismiss_reminder(db_session, "owner", reminder_id, now=start + timedelta(seconds=1))
    await db_session.commit()
    db_session.expire_all()
    reminder = await db_session.scalar(select(Reminder).where(Reminder.id == reminder_id))
    notification = await db_session.scalar(select(InAppNotification))
    assert reminder.status == "dismissed"
    assert notification.dismissed_at == start + timedelta(seconds=1)
    assert notification.dismissed_at.tzinfo == timezone.utc
    result = await deliver_due_reminders(db_session, now=start + timedelta(days=1))
    assert result["examined"] == 0


@pytest.mark.asyncio
async def test_schedule_reminder_accepts_deadline_and_uses_schedule_title(db_session):
    await seed_user_and_task(db_session)
    deadline = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
    schedule = PlanningSchedule(
        id="schedule", owner_id="owner", node_id="node", schedule_kind="deadline",
        deadline_at=deadline, timezone="Asia/Kolkata", status="active",
    )
    db_session.add(schedule)
    await db_session.flush()
    reminder = await create_reminder(db_session, "owner", {
        "schedule_id": schedule.id, "offset_seconds": 300,
    })
    assert reminder.schedule_id == schedule.id
    assert reminder.occurrence_id is None
    assert reminder.fire_at == deadline - timedelta(minutes=5)
    assert reminder.fire_at.tzinfo == timezone.utc


@pytest.mark.asyncio
async def test_cancelled_reminder_is_not_delivered(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    reminder.status = "cancelled"
    await db_session.commit()
    result = await deliver_due_reminders(db_session, now=start)
    assert result["examined"] == 0


def test_due_query_compiles_to_mysql_skip_locked():
    now = datetime(2026, 12, 7, 10, tzinfo=timezone.utc)
    statement = _due_reminders_statement(InAppReminderProvider(), 25, now)
    compiled = str(statement.compile(dialect=mysql.dialect(), compile_kwargs={"literal_binds": True})).upper()
    assert "FOR UPDATE SKIP LOCKED" in compiled
    assert "LIMIT 25" in compiled



@pytest.mark.asyncio
async def test_one_off_time_block_schedule_is_referenced_directly(db_session):
    await seed_user_and_task(db_session)
    start = datetime(2026, 12, 9, 9, tzinfo=timezone.utc)
    schedule = PlanningSchedule(
        id="one-off-schedule", owner_id="owner", node_id="node",
        schedule_kind="time_block", planned_start_at=start,
        planned_end_at=start + timedelta(hours=1), timezone="Asia/Kolkata",
        status="active",
    )
    db_session.add(schedule)
    await db_session.flush()

    reminder = await create_reminder(db_session, "owner", {
        "schedule_id": schedule.id, "offset_seconds": 900,
    })
    assert reminder.schedule_id == schedule.id
    assert reminder.occurrence_id is None
    assert reminder.fire_at == start - timedelta(minutes=15)
    assert reminder.fire_at.tzinfo == timezone.utc


@pytest.mark.asyncio
async def test_create_rejects_missing_or_inactive_schedule_and_missing_occurrence(db_session):
    await seed_user_and_task(db_session)
    with pytest.raises(LookupError):
        await create_reminder(db_session, "owner", {
            "occurrence_id": "missing-occurrence", "fire_at": datetime.now(timezone.utc),
        })
    with pytest.raises(LookupError):
        await create_reminder(db_session, "owner", {
            "schedule_id": "missing-schedule", "fire_at": datetime.now(timezone.utc),
        })
    inactive = PlanningSchedule(
        id="inactive-schedule", owner_id="owner", node_id="node",
        schedule_kind="deadline", deadline_at=datetime(2026, 12, 8, tzinfo=timezone.utc),
        timezone="UTC", status="cancelled",
    )
    db_session.add(inactive)
    await db_session.flush()
    with pytest.raises(ValueError):
        await create_reminder(db_session, "owner", {
            "schedule_id": inactive.id, "fire_at": datetime.now(timezone.utc),
        })


@pytest.mark.asyncio
async def test_cancelled_occurrence_is_not_delivered(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    occurrence.status = "cancelled"
    await db_session.commit()
    result = await deliver_due_reminders(db_session, now=start)
    await db_session.refresh(reminder)
    assert result["skipped"] == 1
    assert reminder.status == "cancelled"
    assert await db_session.scalar(select(func.count()).select_from(InAppNotification)) == 0


@pytest.mark.asyncio
async def test_generated_reminder_moves_when_occurrence_is_rescheduled(db_session):
    await seed_user_and_task(db_session)
    rule, occurrence, start = await seed_occurrence(db_session)
    created = await sync_occurrence_reminders(db_session, now=start - timedelta(hours=1))
    assert created == 1
    reminder = await db_session.scalar(select(Reminder))
    occurrence.scheduled_start_at = start + timedelta(hours=2)
    await db_session.commit()

    old_due = await deliver_due_reminders(db_session, now=start)
    await db_session.refresh(reminder)
    assert old_due["delivered"] == 0
    assert reminder.fire_at == start + timedelta(hours=2) - timedelta(seconds=rule.reminder_offset_seconds)
    assert reminder.delivery_revision == 1
    assert reminder.status == "scheduled"

    new_due = await deliver_due_reminders(db_session, now=reminder.fire_at)
    assert new_due["delivered"] == 1
    assert await db_session.scalar(select(func.count()).select_from(InAppNotification)) == 1


@pytest.mark.asyncio
async def test_retry_limit_moves_reminder_to_terminal_failed_state(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    await db_session.commit()

    class AlwaysFailProvider:
        channel = "in_app"

        async def deliver(self, db, reminder, delivery_key, payload, now):
            raise TimeoutError("provider unavailable")

    now = start
    for attempt in range(8):
        result = await deliver_due_reminders(db_session, provider=AlwaysFailProvider(), now=now)
        assert result["failed"] == 1
        delivery = await db_session.scalar(select(ReminderDelivery))
        assert delivery.attempts == attempt + 1
        if attempt < 7:
            assert delivery.retry_after_at is not None
            now = delivery.retry_after_at
    await db_session.refresh(reminder)
    delivery = await db_session.scalar(select(ReminderDelivery))
    assert reminder.status == "failed"
    assert delivery.status == "failed"
    assert delivery.retry_after_at is None
    with pytest.raises(ValueError):
        await snooze_reminder(
            db_session, "owner", reminder.id, now + timedelta(minutes=10), now=now
        )
    later = await deliver_due_reminders(db_session, provider=AlwaysFailProvider(), now=now + timedelta(days=1))
    assert later["examined"] == 0


@pytest.mark.asyncio
async def test_repeated_worker_cycles_recover_without_duplicate_notifications(db_session):
    from app.domains.reminders.service import run_reminder_cycle

    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    first = await run_reminder_cycle(db_session, now=start)
    second = await run_reminder_cycle(db_session, now=start + timedelta(seconds=10))
    assert first["definitions_created"] == 1
    assert first["delivered"] == 1
    assert second["definitions_created"] == 0
    assert second["delivered"] == 0
    assert await db_session.scalar(select(func.count()).select_from(Reminder)) == 1
    assert await db_session.scalar(select(func.count()).select_from(InAppNotification)) == 1


def test_timezone_boundaries_resolve_dst_gap_and_fold_in_utc():
    from app.domains.recurrence.service import local_wall_time

    # New York's spring-forward 02:30 does not exist; policy shifts to 03:00.
    gap = local_wall_time(datetime(2026, 3, 8).date(), datetime.strptime("02:30", "%H:%M").time(), "America/New_York")
    assert gap == datetime(2026, 3, 8, 7, 0, tzinfo=timezone.utc)
    # Fall-back ambiguity chooses the earlier (fold=0) occurrence.
    fold = local_wall_time(datetime(2026, 11, 1).date(), datetime.strptime("01:30", "%H:%M").time(), "America/New_York")
    assert fold == datetime(2026, 11, 1, 5, 30, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_patch_edits_fire_time_and_delete_removes_reminder_history(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(
        db_session, "owner", {"occurrence_id": occurrence.id, "fire_at": start},
        request_key="delete-request-key-0001",
        request_hash=request_payload_hash({"occurrence_id": occurrence.id, "fire_at": start.isoformat()}),
    )
    await db_session.commit()
    reminder_id = reminder.id
    user = await db_session.get(User, "owner")

    edited_time = start + timedelta(minutes=20)
    response = await patch_reminder_endpoint(
        reminder_id, ReminderPatch(fire_at=edited_time), user, None, db_session
    )
    await db_session.refresh(reminder)
    assert json.loads(response.body)["data"]["reminder"]["fireAt"].endswith("Z")
    assert reminder.fire_at == edited_time
    assert reminder.delivery_revision == 1

    await deliver_due_reminders(db_session, now=edited_time)
    assert await db_session.scalar(select(func.count()).select_from(InAppNotification)) == 1
    deleted = await delete_reminder_endpoint(reminder_id, user, None, db_session)
    assert json.loads(deleted.body)["data"]["deleted"] is True
    assert await db_session.scalar(select(func.count()).select_from(Reminder)) == 0
    assert await db_session.scalar(select(func.count()).select_from(ReminderDelivery)) == 0
    assert await db_session.scalar(select(func.count()).select_from(InAppNotification)) == 0
    assert await db_session.scalar(select(func.count()).select_from(ReminderRequest)) == 0


@pytest.mark.asyncio
async def test_deleted_occurrence_is_cancelled_before_delivery(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    await db_session.delete(occurrence)
    await db_session.commit()
    result = await deliver_due_reminders(db_session, now=start)
    await db_session.refresh(reminder)
    assert result["skipped"] == 1
    assert reminder.status == "cancelled"
    assert await db_session.scalar(select(func.count()).select_from(InAppNotification)) == 0


def test_fire_at_with_non_utc_offset_is_normalized_to_utc():
    payload = ReminderCreate.model_validate({
        "scheduleId": "12345678-1234-5678-1234-567812345678",
        "fireAt": "2026-12-07T15:30:00+05:30",
        "timezone": "Asia/Kolkata",
    })
    assert payload.fire_at == datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_due_boundary_is_inclusive_and_pre_boundary_is_not_due(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    before = await deliver_due_reminders(db_session, now=start - timedelta(microseconds=1))
    assert before["examined"] == 0
    at_boundary = await deliver_due_reminders(db_session, now=start)
    assert at_boundary["delivered"] == 1


@pytest.mark.asyncio
async def test_create_request_idempotency_replays_and_rejects_payload_mismatch(db_session):
    await seed_user_and_task(db_session)
    start = datetime(2026, 12, 9, 9, tzinfo=timezone.utc)
    schedule = PlanningSchedule(
        id="request-idem-schedule", owner_id="owner", node_id="node",
        schedule_kind="time_block", planned_start_at=start,
        planned_end_at=start + timedelta(hours=1), timezone="UTC", status="active",
    )
    db_session.add(schedule)
    await db_session.flush()
    values = {"schedule_id": schedule.id, "fire_at": start, "delivery_channel": "in_app"}
    digest = request_payload_hash({"schedule_id": schedule.id, "fire_at": start.isoformat()})
    first = await create_reminder(
        db_session, "owner", values, request_key="create-request-0001", request_hash=digest
    )
    await db_session.commit()
    replay = await create_reminder(
        db_session, "owner", values, request_key="create-request-0001", request_hash=digest
    )
    assert replay.id == first.id
    assert await db_session.scalar(select(func.count()).select_from(Reminder)) == 1
    assert await db_session.scalar(select(func.count()).select_from(ReminderRequest)) == 1
    with pytest.raises(IdempotencyKeyReuseError):
        await create_reminder(
            db_session, "owner",
            {"schedule_id": schedule.id, "fire_at": start + timedelta(minutes=5)},
            request_key="create-request-0001",
            request_hash=request_payload_hash({"schedule_id": schedule.id, "fire_at": "different"}),
        )


@pytest.mark.asyncio
async def test_snooze_request_idempotency_does_not_increment_revision_twice(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    await db_session.commit()
    until = start + timedelta(minutes=20)
    digest = request_payload_hash({"reminder_id": reminder.id, "payload": {"snooze_until": until.isoformat()}})
    first = await snooze_reminder(
        db_session, "owner", reminder.id, until, now=start,
        idempotency_key="snooze-request-0001", request_hash=digest,
    )
    await db_session.commit()
    replay = await snooze_reminder(
        db_session, "owner", reminder.id, until, now=start + timedelta(seconds=30),
        idempotency_key="snooze-request-0001", request_hash=digest,
    )
    assert replay.id == first.id
    assert replay.delivery_revision == 1
    assert replay.fire_at == until
    assert await db_session.scalar(select(func.count()).select_from(ReminderRequest)) == 1
    with pytest.raises(IdempotencyKeyReuseError):
        await snooze_reminder(
            db_session, "owner", reminder.id, until + timedelta(minutes=5), now=start,
            idempotency_key="snooze-request-0001",
            request_hash=request_payload_hash({"reminder_id": reminder.id, "payload": {"snooze_until": "different"}}),
        )
    _, other_occurrence, other_start = await seed_occurrence(
        db_session, occurrence_id="other-snooze-occurrence"
    )
    other_reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": other_occurrence.id, "fire_at": other_start,
    })
    with pytest.raises(IdempotencyKeyReuseError):
        await snooze_reminder(
            db_session, "owner", other_reminder.id, until, now=start,
            idempotency_key="snooze-request-0001",
            request_hash=request_payload_hash({
                "reminder_id": other_reminder.id,
                "payload": {"snooze_until": until.isoformat()},
            }),
        )


@pytest.mark.asyncio
async def test_create_endpoint_uses_idempotency_key_header_contract(db_session):
    await seed_user_and_task(db_session)
    user = await db_session.get(User, "owner")
    start = datetime(2026, 12, 10, 9, tzinfo=timezone.utc)
    schedule_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    db_session.add(PlanningSchedule(
        id=schedule_id, owner_id="owner", node_id="node",
        schedule_kind="deadline", deadline_at=start, timezone="UTC", status="active",
    ))
    await db_session.flush()
    payload = ReminderCreate.model_validate({
        "scheduleId": schedule_id,
        "fireAt": start.isoformat(),
    })
    first = await post_reminder(payload, "create-header-key-0001", user, None, db_session)
    second = await post_reminder(payload, "create-header-key-0001", user, None, db_session)
    first_data = json.loads(first.body)["data"]["reminder"]
    second_data = json.loads(second.body)["data"]["reminder"]
    assert first_data["id"] == second_data["id"]
    assert await db_session.scalar(select(func.count()).select_from(Reminder)) == 1


@pytest.mark.asyncio
async def test_snooze_endpoint_replays_idempotency_key_without_second_revision(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    await db_session.commit()
    user = await db_session.get(User, "owner")
    payload = ReminderSnooze.model_validate({"durationSeconds": 600})
    first = await post_snooze(reminder.id, payload, "snooze-header-key-0001", user, None, db_session)
    second = await post_snooze(reminder.id, payload, "snooze-header-key-0001", user, None, db_session)
    first_data = json.loads(first.body)["data"]["reminder"]
    second_data = json.loads(second.body)["data"]["reminder"]
    assert first_data["id"] == second_data["id"] == reminder.id
    assert first_data["fireAt"] == second_data["fireAt"]
    assert reminder.delivery_revision == 1
    assert await db_session.scalar(select(func.count()).select_from(ReminderRequest)) == 1


@pytest.mark.asyncio
async def test_create_request_key_is_reusable_after_transaction_rollback(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    await db_session.commit()
    values = {"occurrence_id": occurrence.id, "fire_at": start}
    digest = request_payload_hash({
        "occurrence_id": occurrence.id, "fire_at": start.isoformat(),
    })
    await db_session.execute(update(User).where(User.id == "owner").values(name="rollback-marker"))
    await create_reminder(
        db_session, "owner", values,
        request_key="rollback-create-key-0001", request_hash=digest,
    )
    await db_session.rollback()
    assert await db_session.scalar(select(func.count()).select_from(Reminder)) == 0
    assert await db_session.scalar(select(func.count()).select_from(ReminderRequest)) == 0
    retry = await create_reminder(
        db_session, "owner", values,
        request_key="rollback-create-key-0001", request_hash=digest,
    )
    await db_session.commit()
    assert await db_session.scalar(select(func.count()).select_from(Reminder)) == 1
    assert await db_session.scalar(select(func.count()).select_from(ReminderRequest)) == 1
    assert retry.status == "scheduled"


@pytest.mark.asyncio
async def test_snooze_request_key_is_reusable_after_transaction_rollback(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    reminder = await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
    })
    await db_session.commit()
    until = start + timedelta(minutes=25)
    digest = request_payload_hash({
        "reminder_id": reminder.id, "payload": {"snooze_until": until.isoformat()},
    })
    await db_session.execute(update(User).where(User.id == "owner").values(name="rollback-marker"))
    await snooze_reminder(
        db_session, "owner", reminder.id, until, now=start,
        idempotency_key="rollback-snooze-key-0001", request_hash=digest,
    )
    await db_session.rollback()
    await db_session.refresh(reminder)
    assert reminder.delivery_revision == 0
    await snooze_reminder(
        db_session, "owner", reminder.id, until, now=start,
        idempotency_key="rollback-snooze-key-0001", request_hash=digest,
    )
    await db_session.commit()
    assert reminder.delivery_revision == 1
    assert await db_session.scalar(select(func.count()).select_from(ReminderRequest)) == 1


@pytest.mark.asyncio
async def test_http_request_key_cannot_collide_with_internal_occurrence_key(db_session):
    await seed_user_and_task(db_session)
    _, occurrence, start = await seed_occurrence(db_session)
    internal_key = f"occurrence:{occurrence.id}:reminder"
    await create_reminder(db_session, "owner", {
        "occurrence_id": occurrence.id, "fire_at": start,
        "idempotency_key": internal_key,
    })
    with pytest.raises(IdempotencyKeyReuseError):
        await create_reminder(
            db_session, "owner",
            {"occurrence_id": occurrence.id, "fire_at": start + timedelta(minutes=1)},
            request_key=internal_key,
            request_hash=request_payload_hash({
                "occurrence_id": occurrence.id,
                "fire_at": (start + timedelta(minutes=1)).isoformat(),
            }),
        )
