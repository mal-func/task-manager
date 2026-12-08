"""Integration coverage against Agent 2's actual planning/recurrence models."""
from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
import app.models  # noqa: F401 - register shared FK targets
from app.models import MemoryNode, User
from app.domains.events.recorder import record_event
from app.domains.events.queries import user_history

planning_models = pytest.importorskip(
    "app.domains.planning.models", reason="planning workstream is not on the selected base"
)
recurrence_models = pytest.importorskip(
    "app.domains.recurrence.models", reason="recurrence workstream is not on the selected base"
)
PlanningSchedule = planning_models.PlanningSchedule
RecurrenceRule = recurrence_models.RecurrenceRule
TaskOccurrence = recurrence_models.TaskOccurrence


@pytest.mark.asyncio
async def test_scoped_planned_timeline_excludes_proposed_availability_and_includes_occurrences():
    from app.domains.timeline.planning_timeline import reconstruct_planning_timeline

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner_id, node_id = str(uuid4()), str(uuid4())
    schedule_id, availability_id = str(uuid4()), str(uuid4())
    rule_id, occurrence_id = str(uuid4()), str(uuid4())
    left = datetime(2026, 12, 7, 0, tzinfo=timezone.utc)
    right = datetime(2026, 12, 8, 0, tzinfo=timezone.utc)

    async with factory() as db:
        db.add_all([
            User(id=owner_id, email=f"{owner_id}@example.test", name="Owner", password_hash="x"),
            MemoryNode(id=node_id, owner_id=owner_id, node_type="activity", title="Research", properties={}),
        ])
        await db.flush()
        db.add_all([
            PlanningSchedule(id=schedule_id, owner_id=owner_id, node_id=node_id,
                schedule_kind="period", planned_start_at=left, planned_end_at=right,
                timezone="UTC", status="active"),
            PlanningSchedule(id=availability_id, owner_id=owner_id, node_id=None,
                schedule_kind="availability", planned_start_at=left, planned_end_at=right,
                timezone="UTC", status="active"),
            RecurrenceRule(id=rule_id, owner_id=owner_id, node_id=node_id,
                frequency="daily", interval=1, timezone="Asia/Kolkata",
                start_date=date(2026, 12, 7), status="active"),
            TaskOccurrence(id=occurrence_id, owner_id=owner_id, recurrence_rule_id=rule_id,
                node_id=node_id, occurrence_key="2026-12-07Tdate[Asia/Kolkata]",
                scheduled_date=date(2026, 12, 7), status="pending"),
        ])
        await db.flush()
        await record_event(db, owner_id=owner_id, event_type="scheduled",
            entity_type="schedule", entity_id=schedule_id, node_id=node_id,
            occurred_at=left, idempotency_key="planning-schedule-created")
        await db.commit()

        history = await user_history(db, owner_id, from_at=left, to_at=right)
        result = await reconstruct_planning_timeline(
            db, owner_id, left, right, scope_node_id=node_id
        )
        assert [event["eventType"] for event in history] == ["scheduled"]
        schedule_ids = {item["id"] for item in result["schedules"]}
        assert schedule_ids == {schedule_id}
        assert availability_id not in schedule_ids
        unscoped = await reconstruct_planning_timeline(db, owner_id, left, right)
        assert {item["id"] for item in unscoped["schedules"]} == {schedule_id}
        assert all(item["id"] != availability_id for item in unscoped["schedules"])
        assert result["occurrences"][0]["id"] == occurrence_id

    await engine.dispose()
