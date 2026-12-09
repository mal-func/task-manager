"""Real MySQL concurrency coverage for HTTP request idempotency.

Run with MYSQL_TEST_DATABASE_URL=mysql+asyncmy://... against an isolated MySQL 8 database.
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import func, inspect, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.domains.planning.models import PlanningSchedule
from app.domains.recurrence.models import RecurrenceRule, TaskOccurrence
from app.domains.reminders.models import (
    InAppNotification,
    Reminder,
    ReminderDelivery,
    ReminderRequest,
)
from app.domains.reminders.providers import InAppReminderProvider
from app.domains.reminders.service import (
    deliver_due_reminders,
    IdempotencyKeyReuseError,
    create_reminder,
    request_payload_hash,
    snooze_reminder,
)
from app.models import MemoryNode, User


MYSQL_URL = os.getenv("MYSQL_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not MYSQL_URL, reason="MYSQL_TEST_DATABASE_URL is not configured")


@pytest.fixture
async def mysql_sessions():
    engine = create_async_engine(MYSQL_URL, pool_size=8, max_overflow=0, connect_args={"allow_public_key_retrieval": True})
    required_tables = [
        User.__table__,
        MemoryNode.__table__,
        PlanningSchedule.__table__,
        RecurrenceRule.__table__,
        TaskOccurrence.__table__,
        Reminder.__table__,
        ReminderRequest.__table__,
        ReminderDelivery.__table__,
        InAppNotification.__table__,
    ]
    async with engine.begin() as connection:
        created_tables = await connection.run_sync(
            lambda sync_connection: [
                table for table in required_tables
                if table.name not in inspect(sync_connection).get_table_names()
            ]
        )
        await connection.run_sync(
            lambda sync_connection: Base.metadata.create_all(
                sync_connection, tables=required_tables, checkfirst=True
            )
        )
    yield async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda sync_connection: Base.metadata.drop_all(
                sync_connection, tables=created_tables, checkfirst=True
            )
        )
    await engine.dispose()


async def seed_schedule(factory):
    owner_id = str(uuid4())
    node_id = str(uuid4())
    schedule_id = str(uuid4())
    start = datetime.now(timezone.utc) + timedelta(hours=2)
    async with factory() as db:
        db.add(User(
            id=owner_id,
            email=f"{owner_id}@example.com",
            name="idempotency integration test",
            password_hash="test-hash",
        ))
        await db.flush()
        db.add(MemoryNode(
            id=node_id,
            owner_id=owner_id,
            node_type="task",
            title="MySQL idempotency test",
            properties={},
            status="active",
        ))
        await db.flush()
        db.add(PlanningSchedule(
            id=schedule_id,
            owner_id=owner_id,
            node_id=node_id,
            schedule_kind="deadline",
            deadline_at=start,
            timezone="UTC",
            status="active",
        ))
        await db.commit()
    return owner_id, schedule_id, start


@pytest.mark.asyncio
async def test_mysql_concurrent_duplicate_create_and_retry_replay(mysql_sessions):
    owner_id, schedule_id, start = await seed_schedule(mysql_sessions)
    key = f"mysql-create-{uuid4()}"
    values = {"schedule_id": schedule_id, "fire_at": start, "delivery_channel": "in_app"}
    digest = request_payload_hash({"schedule_id": schedule_id, "fire_at": start.isoformat()})

    barrier = asyncio.Barrier(2)

    async def create_once():
        async with mysql_sessions() as db:
            await barrier.wait()
            reminder = await create_reminder(
                db, owner_id, values, request_key=key, request_hash=digest
            )
            await db.commit()
            return reminder.id

    first_id, second_id = await asyncio.gather(create_once(), create_once())
    assert first_id == second_id

    async with mysql_sessions() as db:
        replay = await create_reminder(
            db, owner_id, values, request_key=key, request_hash=digest
        )
        assert replay.id == first_id
        assert await db.scalar(select(func.count()).select_from(Reminder).where(
            Reminder.owner_id == owner_id
        )) == 1
        assert await db.scalar(select(func.count()).select_from(ReminderRequest).where(
            ReminderRequest.owner_id == owner_id,
            ReminderRequest.idempotency_key == key,
        )) == 1
        with pytest.raises(IdempotencyKeyReuseError):
            await create_reminder(
                db, owner_id,
                {"schedule_id": schedule_id, "fire_at": start + timedelta(minutes=1)},
                request_key=key,
                request_hash=request_payload_hash({"schedule_id": schedule_id, "fire_at": "changed"}),
            )


@pytest.mark.asyncio
async def test_mysql_concurrent_snooze_retry_only_advances_one_revision(mysql_sessions):
    owner_id, schedule_id, start = await seed_schedule(mysql_sessions)
    async with mysql_sessions() as db:
        reminder = await create_reminder(
            db, owner_id, {"schedule_id": schedule_id, "fire_at": start}
        )
        await db.commit()
        reminder_id = reminder.id

    key = f"mysql-snooze-{uuid4()}"
    until = start + timedelta(minutes=30)
    digest = request_payload_hash({"reminder_id": reminder_id, "payload": {"snooze_until": until.isoformat()}})

    barrier = asyncio.Barrier(2)

    async def snooze_once():
        async with mysql_sessions() as db:
            await barrier.wait()
            reminder = await snooze_reminder(
                db, owner_id, reminder_id, until,
                idempotency_key=key, request_hash=digest,
            )
            await db.commit()
            return reminder.id, reminder.delivery_revision

    results = await asyncio.gather(snooze_once(), snooze_once())
    assert results == [(reminder_id, 1), (reminder_id, 1)]

    async with mysql_sessions() as db:
        reminder = await db.get(Reminder, reminder_id)
        assert reminder.delivery_revision == 1
        assert reminder.fire_at == until.replace(microsecond=0)
        assert await db.scalar(select(func.count()).select_from(ReminderRequest).where(
            ReminderRequest.owner_id == owner_id,
            ReminderRequest.idempotency_key == key,
        )) == 1
        with pytest.raises(IdempotencyKeyReuseError):
            await snooze_reminder(
                db, owner_id, reminder_id, until + timedelta(minutes=5),
                idempotency_key=key,
                request_hash=request_payload_hash({"reminder_id": reminder_id, "payload": {"snooze_until": "different"}}),
            )


async def run_worker_session(factory, provider):
    async with factory() as db:
        return await deliver_due_reminders(db, provider=provider, batch_size=10)


@pytest.mark.asyncio
async def test_mysql_two_workers_skip_locked_claim_delivers_once(mysql_sessions):
    """Two independent worker sessions contend for one due reminder."""
    owner_id, schedule_id, _start = await seed_schedule(mysql_sessions)
    fire_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    async with mysql_sessions() as db:
        reminder = await create_reminder(
            db, owner_id, {"schedule_id": schedule_id, "fire_at": fire_at}
        )
        await db.commit()
        reminder_id = reminder.id

    class BlockingInAppProvider:
        channel = "in_app"

        def __init__(self):
            self.started = asyncio.Event()
            self.release = asyncio.Event()
            self.calls = 0
            self.delegate = InAppReminderProvider()

        async def deliver(self, db, reminder, delivery_key, payload, now):
            self.calls += 1
            self.started.set()
            await self.release.wait()
            return await self.delegate.deliver(db, reminder, delivery_key, payload, now)

    provider = BlockingInAppProvider()
    worker_one = asyncio.create_task(run_worker_session(mysql_sessions, provider))
    try:
        await asyncio.wait_for(provider.started.wait(), timeout=10)
        # Worker one is inside provider delivery while retaining its InnoDB row lock.
        worker_two = await asyncio.wait_for(
            run_worker_session(mysql_sessions, provider), timeout=10
        )
        assert worker_two["examined"] == 0
    finally:
        provider.release.set()

    worker_one_result = await asyncio.wait_for(worker_one, timeout=10)
    assert worker_one_result["delivered"] == 1
    assert provider.calls == 1

    async with mysql_sessions() as db:
        reminder = await db.get(Reminder, reminder_id)
        delivery = await db.scalar(select(ReminderDelivery).where(
            ReminderDelivery.reminder_id == reminder_id
        ))
        notifications = list(await db.scalars(select(InAppNotification).where(
            InAppNotification.reminder_id == reminder_id
        )))
        assert reminder.status == "delivered"
        assert delivery.status == "delivered"
        assert delivery.attempts == 1
        assert len(notifications) == 1
