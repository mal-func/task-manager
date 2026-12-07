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
    assert schedule.deadline_at == datetime.fromisoformat("2026-04-01T12:00:00+05:30")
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
