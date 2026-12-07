from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from app.domains.planning.schemas import ScheduleCreate


def test_date_only_period_is_valid_without_inventing_midnight_utc():
    schedule = ScheduleCreate.model_validate({
        "nodeId": "12345678-1234-5678-1234-567812345678",
        "scheduleKind": "period",
        "plannedStartDate": "2026-01-01",
        "plannedEndDate": "2026-03-31",
        "timezone": "Asia/Kolkata",
    })
    assert schedule.planned_start_date == date(2026, 1, 1)
    assert schedule.planned_start_at is None
    assert schedule.planned_end_at is None


def test_deadline_is_independent_of_planned_end():
    schedule = ScheduleCreate.model_validate({
        "nodeId": "12345678-1234-5678-1234-567812345678",
        "scheduleKind": "deadline",
        "deadlineAt": "2026-04-01T12:00:00+05:30",
        "timezone": "Asia/Kolkata",
        "targetDurationSeconds": 3600,
    })
    assert schedule.deadline_at == datetime(2026, 4, 1, 6, 30, tzinfo=timezone.utc)
    assert schedule.planned_end_at is None


def test_time_block_requires_both_instant_boundaries():
    with pytest.raises(ValidationError):
        ScheduleCreate.model_validate({
            "nodeId": "12345678-1234-5678-1234-567812345678",
            "scheduleKind": "time_block",
            "plannedStartAt": "2026-04-01T09:00:00Z",
            "timezone": "UTC",
        })


def test_invalid_timezone_and_naive_datetimes_are_rejected():
    with pytest.raises(ValidationError):
        ScheduleCreate.model_validate({
            "nodeId": "12345678-1234-5678-1234-567812345678",
            "scheduleKind": "deadline",
            "deadlineAt": "2026-04-01T09:00:00",
            "timezone": "Not/AZone",
        })


def test_end_before_start_is_rejected():
    with pytest.raises(ValidationError):
        ScheduleCreate.model_validate({
            "nodeId": "12345678-1234-5678-1234-567812345678",
            "scheduleKind": "time_block",
            "plannedStartAt": "2026-04-02T09:00:00Z",
            "plannedEndAt": "2026-04-01T09:00:00Z",
            "timezone": "UTC",
        })



def test_availability_is_user_level_and_requires_a_complete_date_window():
    availability = ScheduleCreate.model_validate({
        "scheduleKind": "availability",
        "plannedStartDate": "2026-12-08",
        "plannedEndDate": "2026-12-12",
        "timezone": "Asia/Kolkata",
    })
    assert availability.node_id is None
    assert availability.schedule_kind == "availability"
    assert availability.planned_start_date == date(2026, 12, 8)
    assert availability.planned_end_date == date(2026, 12, 12)


@pytest.mark.parametrize("payload", [
    {"scheduleKind": "availability", "plannedStartDate": "2026-12-08"},
    {
        "scheduleKind": "availability",
        "nodeId": "12345678-1234-5678-1234-567812345678",
        "plannedStartDate": "2026-12-08",
        "plannedEndDate": "2026-12-12",
    },
    {
        "scheduleKind": "availability",
        "plannedStartAt": "2026-12-08T09:00:00Z",
        "plannedEndAt": "2026-12-08T17:00:00Z",
        "targetDurationSeconds": 3600,
    },
])
def test_invalid_availability_shapes_are_rejected(payload):
    with pytest.raises(ValidationError):
        ScheduleCreate.model_validate(payload)


def test_availability_requires_a_strictly_ordered_window():
    with pytest.raises(ValidationError):
        ScheduleCreate.model_validate({
            "scheduleKind": "availability",
            "plannedStartAt": "2026-12-08T17:00:00Z",
            "plannedEndAt": "2026-12-08T09:00:00Z",
        })


def test_schedule_model_persists_idempotency_key_and_request_hash():
    from app.domains.planning.models import PlanningSchedule

    assert "idempotency_key" in PlanningSchedule.__table__.c
    assert "request_hash" in PlanningSchedule.__table__.c
    assert any(
        constraint.name == "uq_planning_schedule_request_key"
        for constraint in PlanningSchedule.__table__.constraints
    )



@pytest.mark.asyncio
async def test_calendar_scope_includes_primary_descendants_but_excludes_cross_links():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.database import Base
    from app.domains.planning.service import get_scope_node_ids
    from app.models import MemoryNode, MemoryRelationship, User

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as db:
        db.add(User(id="owner", email="owner@example.com", name="Owner", password_hash="hash"))
        for node_id in ("root", "child", "grandchild", "cross_linked"):
            db.add(MemoryNode(
                id=node_id, owner_id="owner", node_type="life_area",
                title=node_id, properties={}, status="active",
            ))
        await db.flush()
        db.add_all([
            MemoryRelationship(
                id="edge-1", owner_id="owner", source_node_id="child",
                target_node_id="root", relationship_type="part of", properties={},
            ),
            MemoryRelationship(
                id="edge-2", owner_id="owner", source_node_id="root",
                target_node_id="grandchild", relationship_type="contains", properties={},
            ),
            MemoryRelationship(
                id="edge-3", owner_id="owner", source_node_id="cross_linked",
                target_node_id="root", relationship_type="related to", properties={},
            ),
        ])
        await db.flush()
        result = await get_scope_node_ids(db, "owner", "root")
        assert result == {"root", "child", "grandchild"}
    await engine.dispose()
