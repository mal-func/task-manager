"""Planning and recurrence lifecycle writes use the canonical event recorder."""
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.domains.events.models import DomainEvent
from app.domains.planning.models import PlanningSchedule
from app.domains.planning.router import create_schedule, update_schedule
from app.domains.planning.schemas import ScheduleCreate, SchedulePatch
from app.domains.recurrence.models import RecurrenceRule, TaskOccurrence
from app.domains.recurrence.router import create_rule, list_occurrences, update_occurrence
from app.domains.recurrence.schemas import OccurrencePatch, RecurrenceRuleCreate
from app.models import MemoryNode, User


@pytest.mark.asyncio
async def test_schedule_and_recurrence_lifecycle_is_recorded_atomically():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    owner_id = str(uuid4())
    node_id = str(uuid4())
    async with factory() as db:
        owner = User(
            id=owner_id,
            email=f"{owner_id}@example.test",
            name="Owner",
            password_hash="test",
        )
        node = MemoryNode(
            id=node_id,
            owner_id=owner_id,
            node_type="activity",
            title="Research",
            properties={},
            status="active",
        )
        db.add_all([owner, node])
        await db.commit()

        today = datetime.now(timezone.utc).date()
        start = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=9)
        end = start + timedelta(hours=1)
        await create_schedule(
            ScheduleCreate.model_validate({
                "nodeId": node_id,
                "scheduleKind": "time_block",
                "plannedStartAt": start.isoformat(),
                "plannedEndAt": end.isoformat(),
                "timezone": "UTC",
            }),
            "schedule-create-key",
            owner,
            None,
            db,
        )
        schedule = await db.scalar(select(PlanningSchedule).where(
            PlanningSchedule.owner_id == owner_id,
        ))
        assert schedule is not None
        assert await db.scalar(select(DomainEvent).where(
            DomainEvent.entity_id == schedule.id,
            DomainEvent.event_type == "scheduled",
        )) is not None

        moved_start = start + timedelta(hours=2)
        await update_schedule(
            schedule.id,
            SchedulePatch.model_validate({
                "plannedStartAt": moved_start.isoformat(),
                "plannedEndAt": (moved_start + timedelta(hours=1)).isoformat(),
            }),
            owner,
            None,
            db,
        )
        assert await db.scalar(select(DomainEvent).where(
            DomainEvent.entity_id == schedule.id,
            DomainEvent.event_type == "rescheduled",
        )) is not None

        await create_schedule(
            ScheduleCreate.model_validate({
                "scheduleKind": "availability",
                "plannedStartAt": start.isoformat(),
                "plannedEndAt": end.isoformat(),
                "timezone": "UTC",
            }),
            "availability-create-key",
            owner,
            None,
            db,
        )
        availability_event = await db.scalar(select(DomainEvent).where(
            DomainEvent.owner_id == owner_id,
            DomainEvent.event_type == "availability_created",
        ))
        assert availability_event is not None
        assert availability_event.node_id is None

        await create_rule(
            RecurrenceRuleCreate.model_validate({
                "nodeId": node_id,
                "frequency": "daily",
                "interval": 1,
                "timezone": "UTC",
                "startDate": today.isoformat(),
            }),
            "recurrence-create-key",
            owner,
            None,
            db,
        )
        rule = await db.scalar(select(RecurrenceRule).where(
            RecurrenceRule.owner_id == owner_id,
        ))
        assert rule is not None
        assert await db.scalar(select(DomainEvent).where(
            DomainEvent.entity_id == rule.id,
            DomainEvent.event_type == "recurrence_created",
        )) is not None

        await list_occurrences(
            today,
            today + timedelta(days=1),
            None,
            None,
            owner,
            db,
        )
        occurrences = list(await db.scalars(select(TaskOccurrence).where(
            TaskOccurrence.owner_id == owner_id,
            TaskOccurrence.recurrence_rule_id == rule.id,
        )))
        assert len(occurrences) == 2
        generated_events = list(await db.scalars(select(DomainEvent).where(
            DomainEvent.owner_id == owner_id,
            DomainEvent.event_type == "occurrence_generated",
        )))
        assert len(generated_events) == 2

        await update_occurrence(
            occurrences[0].id,
            OccurrencePatch.model_validate({"status": "completed"}),
            owner,
            None,
            db,
        )
        assert await db.scalar(select(DomainEvent).where(
            DomainEvent.entity_id == occurrences[0].id,
            DomainEvent.event_type == "occurrence_completed",
        )) is not None

    await engine.dispose()
