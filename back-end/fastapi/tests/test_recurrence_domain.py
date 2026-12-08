from datetime import date, datetime, time, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.domains.recurrence.schemas import OccurrencePatch, RecurrenceRuleCreate
from app.domains.recurrence.service import (
    local_wall_time,
    make_rescheduled_occurrence,
    mark_overdue,
    occurrence_dates,
    occurrence_key_for,
    transition_occurrence_status,
)


def rule(**overrides):
    values = {
        "start_date": date(2026, 1, 1),
        "end_date": None,
        "frequency": "daily",
        "interval": 1,
        "by_weekday": None,
        "max_occurrences": None,
        "local_time": None,
        "timezone": "UTC",
        "duration_seconds": None,
        "owner_id": "owner",
        "node_id": "node",
        "id": "rule",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_daily_interval_and_max_occurrences():
    item = rule(interval=2, max_occurrences=3)
    assert list(occurrence_dates(item, date(2026, 1, 1), date(2026, 1, 10))) == [
        date(2026, 1, 1), date(2026, 1, 3), date(2026, 1, 5)
    ]


def test_weekly_by_weekday_and_interval():
    item = rule(
        frequency="weekly", interval=2, start_date=date(2026, 1, 5),
        by_weekday=[0, 2], max_occurrences=4,
    )
    assert list(occurrence_dates(item, date(2026, 1, 1), date(2026, 1, 31))) == [
        date(2026, 1, 5), date(2026, 1, 7),
        date(2026, 1, 19), date(2026, 1, 21),
    ]


def test_custom_recurrence_uses_interval_weeks_and_required_weekdays():
    item = rule(
        frequency="custom", interval=2, start_date=date(2026, 1, 5),
        by_weekday=[1, 3],
    )
    assert list(occurrence_dates(item, date(2026, 1, 1), date(2026, 1, 25))) == [
        date(2026, 1, 6), date(2026, 1, 8),
        date(2026, 1, 20), date(2026, 1, 22),
    ]


def test_weekly_intervals_anchor_to_calendar_week_containing_start_date():
    item = rule(
        frequency="custom", interval=2, start_date=date(2026, 1, 1),
        by_weekday=[0, 3], max_occurrences=3,
    )
    assert list(occurrence_dates(item, date(2025, 12, 29), date(2026, 1, 31))) == [
        date(2026, 1, 1), date(2026, 1, 12), date(2026, 1, 15),
    ]


def test_weekly_interval_one_includes_remaining_days_in_start_calendar_week():
    item = rule(
        frequency="weekly", interval=1, start_date=date(2026, 1, 1),
        by_weekday=[0, 3, 5],
    )
    assert list(occurrence_dates(item, date(2026, 1, 1), date(2026, 1, 10))) == [
        date(2026, 1, 1), date(2026, 1, 3), date(2026, 1, 5),
        date(2026, 1, 8), date(2026, 1, 10),
    ]


def test_monthly_leap_day_anchor_clamps_and_returns_to_day_29():
    item = rule(frequency="monthly", start_date=date(2024, 1, 29))
    assert list(occurrence_dates(item, date(2024, 2, 1), date(2025, 3, 31))) == [
        date(2024, 2, 29), date(2024, 3, 29), date(2024, 4, 29),
        date(2024, 5, 29), date(2024, 6, 29), date(2024, 7, 29),
        date(2024, 8, 29), date(2024, 9, 29), date(2024, 10, 29),
        date(2024, 11, 29), date(2024, 12, 29), date(2025, 1, 29),
        date(2025, 2, 28), date(2025, 3, 29),
    ]


def test_monthly_recurrence_clamps_to_last_day_of_short_month():
    item = rule(frequency="monthly", start_date=date(2026, 1, 31))
    assert list(occurrence_dates(item, date(2026, 1, 1), date(2026, 4, 30))) == [
        date(2026, 1, 31), date(2026, 2, 28),
        date(2026, 3, 31), date(2026, 4, 30),
    ]


def test_date_range_and_end_date_are_inclusive():
    item = rule(end_date=date(2026, 1, 3))
    assert list(occurrence_dates(item, date(2026, 1, 2), date(2026, 1, 9))) == [
        date(2026, 1, 2), date(2026, 1, 3)
    ]


def test_daily_local_time_is_generated_as_utc_in_asia_kolkata():
    instant = local_wall_time(date(2026, 7, 1), time(9, 15), "Asia/Kolkata")
    assert instant == datetime(2026, 7, 1, 3, 45, tzinfo=timezone.utc)


def test_nonexistent_dst_wall_time_moves_forward_to_first_valid_minute():
    instant = local_wall_time(date(2026, 3, 8), time(2, 30), "America/New_York")
    assert instant == datetime(2026, 3, 8, 7, 0, tzinfo=timezone.utc)


def test_ambiguous_dst_wall_time_uses_earlier_fold():
    instant = local_wall_time(date(2026, 11, 1), time(1, 30), "America/New_York")
    assert instant == datetime(2026, 11, 1, 5, 30, tzinfo=timezone.utc)


def test_date_only_occurrence_becomes_overdue_after_local_calendar_day():
    occurrence = SimpleNamespace(status="pending", scheduled_start_at=None, scheduled_date=date(2026, 1, 1))
    mark_overdue(occurrence, datetime(2026, 1, 2, 0, 1, tzinfo=timezone.utc), "Asia/Kolkata")
    assert occurrence.status == "overdue"


def test_completed_occurrence_is_terminal_and_has_completion_timestamp():
    occurrence = SimpleNamespace(status="pending", completed_at=None, updated_at=None)
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    transition_occurrence_status(occurrence, "completed", now)
    assert occurrence.status == "completed"
    assert occurrence.completed_at == now
    with pytest.raises(ValueError, match="closed"):
        transition_occurrence_status(occurrence, "in_progress", now)


def test_rescheduling_preserves_old_occurrence_and_links_replacement():
    original = SimpleNamespace(
        id="old", owner_id="owner", recurrence_rule_id="rule", node_id="node",
        schedule_id=None, occurrence_key="2026-01-01", scheduled_date=date(2026, 1, 1),
        scheduled_start_at=None, scheduled_end_at=None, deadline_at=None, status="pending",
    )
    replacement = make_rescheduled_occurrence(original, scheduled_date=date(2026, 1, 2))
    assert original.status == "rescheduled"
    assert replacement.rescheduled_from_occurrence_id == "old"
    assert replacement.scheduled_date == date(2026, 1, 2)
    assert replacement.status == "pending"


def test_terminal_occurrence_cannot_be_rescheduled():
    original = SimpleNamespace(
        id="old", owner_id="owner", recurrence_rule_id="rule", node_id="node",
        schedule_id=None, occurrence_key="2026-01-01", scheduled_date=date(2026, 1, 1),
        scheduled_start_at=None, scheduled_end_at=None, deadline_at=None, status="completed",
    )
    with pytest.raises(ValueError, match="no longer"):
        make_rescheduled_occurrence(original, scheduled_date=date(2026, 1, 2))


def test_custom_rule_requires_weekdays_and_valid_timezone():
    base = {
        "nodeId": "12345678-1234-5678-1234-567812345678",
        "frequency": "custom", "interval": 2, "timezone": "UTC",
        "startDate": "2026-01-01",
    }
    with pytest.raises(ValidationError):
        RecurrenceRuleCreate.model_validate(base)
    with pytest.raises(ValidationError):
        RecurrenceRuleCreate.model_validate({**base, "byWeekday": [7]})


def test_occurrence_patch_rejects_naive_datetimes():
    with pytest.raises(ValidationError):
        OccurrencePatch.model_validate({"scheduledStartAt": "2026-01-01T09:00:00"})


@pytest.mark.asyncio
async def test_occurrence_materialization_is_idempotent():
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.database import Base
    from app.domains.planning.models import PlanningSchedule  # noqa: F401
    from app.domains.recurrence.models import RecurrenceRule, TaskOccurrence
    from app.domains.recurrence.service import materialize_occurrences
    from app.models import MemoryNode, User

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as db:
        owner = User(id="owner", email="owner@example.com", name="Owner", password_hash="hash")
        node = MemoryNode(
            id="node", owner_id="owner", node_type="task", title="Read",
            properties={}, status="active",
        )
        db.add_all([owner, node])
        await db.flush()
        recurrence = RecurrenceRule(
            id="rule", owner_id="owner", node_id="node", frequency="daily",
            interval=1, timezone="Asia/Kolkata", start_date=date(2026, 1, 1),
            local_time="09:00", status="active",
        )
        db.add(recurrence)
        await db.flush()
        first = await materialize_occurrences(db, recurrence, date(2026, 1, 1), date(2026, 1, 3))
        second = await materialize_occurrences(db, recurrence, date(2026, 1, 1), date(2026, 1, 3))
        assert len(first) == 3
        assert all(item.owner_id == "owner" for item in first)
        assert all(item.node_id == "node" for item in first)
        assert all(item.recurrence_rule_id == "rule" for item in first)
        assert second == []
        await db.commit()
        count = await db.scalar(select(func.count()).select_from(TaskOccurrence))
        assert count == 3
    await engine.dispose()


def test_occurrence_patch_normalizes_offset_to_utc():
    patch = OccurrencePatch.model_validate({
        "scheduledStartAt": "2026-01-01T09:00:00+05:30"
    })
    assert patch.scheduled_start_at == datetime(2026, 1, 1, 3, 30, tzinfo=timezone.utc)


def test_occurrence_key_changes_when_timezone_changes():
    first = rule(timezone="Asia/Kolkata")
    second = rule(timezone="UTC")
    assert occurrence_key_for(first, date(2026, 1, 1)) != occurrence_key_for(second, date(2026, 1, 1))


def test_occurrence_patch_cannot_mix_status_and_reschedule():
    with pytest.raises(ValidationError):
        OccurrencePatch.model_validate({
            "status": "completed",
            "scheduledDate": "2026-01-02",
        })



def test_recurrence_rule_persists_idempotency_key_and_request_hash():
    from app.domains.recurrence.models import RecurrenceRule

    assert "idempotencyKey" in RecurrenceRule.__table__.c
    assert "requestHash" in RecurrenceRule.__table__.c
    assert any(
        constraint.name == "uq_recurrence_rule_request_key"
        for constraint in RecurrenceRule.__table__.constraints
    )


def test_weekday_convention_is_monday_zero_through_sunday_six():
    base = {
        "nodeId": "12345678-1234-5678-1234-567812345678",
        "frequency": "weekly",
        "timezone": "UTC",
        "startDate": "2026-01-05",
    }
    rule_data = RecurrenceRuleCreate.model_validate({**base, "byWeekday": [0, 6]})
    assert rule_data.by_weekday == [0, 6]
    with pytest.raises(ValidationError):
        RecurrenceRuleCreate.model_validate({**base, "byWeekday": [7]})
