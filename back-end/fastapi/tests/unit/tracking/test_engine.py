from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from app.domains.tracking.engine import duration_metrics, merge_intervals, validate_transition
from app.domains.tracking.schemas import HistoricalSegment

T0 = datetime(2026, 12, 7, 9, tzinfo=timezone.utc)

def segment(mode, start, end):
    return SimpleNamespace(mode=mode, started_at=T0 + timedelta(minutes=start),
        ended_at=T0 + timedelta(minutes=end) if end is not None else None)

def test_multiple_focus_sessions_are_counted_gross_but_union_once():
    values = [segment("focus", 0, 60), segment("focus", 0, 60),
        segment("background", 15, 45)]
    metrics = duration_metrics(values, T0, T0 + timedelta(hours=1), T0)
    assert metrics == {"focusSeconds": 7200, "backgroundSeconds": 1800,
        "grossTrackedSeconds": 9000, "uniqueElapsedSeconds": 3600, "unassignedSeconds": 0}

def test_unassigned_is_uncovered_elapsed_not_a_timer():
    values = [segment("focus", 10, 20), segment("background", 30, 50)]
    metrics = duration_metrics(values, T0, T0 + timedelta(hours=1), T0)
    assert metrics["unassignedSeconds"] == 1800
    assert metrics["uniqueElapsedSeconds"] == 1800

def test_paused_and_completed_do_not_contribute_segments():
    values = [segment("focus", 0, 10), segment("background", 20, 30)]
    metrics = duration_metrics(values, T0, T0 + timedelta(hours=1), T0)
    assert metrics["grossTrackedSeconds"] == 1200

@pytest.mark.parametrize(("status", "action", "mode", "expected"), [
    ("focus", "pause", None, "paused"), ("background", "pause", None, "paused"),
    ("paused", "resume", "focus", "focus"), ("paused", "resume", "background", "background"),
    ("focus", "set-mode", "background", "background"),
    ("background", "set-mode", "focus", "focus"), ("paused", "complete", None, "completed"), ("focus", "stop", None, "completed"),
])
def test_explicit_state_transitions(status, action, mode, expected):
    assert validate_transition(status, action, mode) == expected

def test_completed_session_cannot_resume_or_pause():
    with pytest.raises(ValueError):
        validate_transition("completed", "resume", "focus")
    with pytest.raises(ValueError):
        validate_transition("completed", "pause")

def test_union_merges_touching_and_overlapping_intervals():
    assert merge_intervals([(T0, T0 + timedelta(minutes=10)),
        (T0 + timedelta(minutes=5), T0 + timedelta(minutes=20)),
        (T0 + timedelta(minutes=20), T0 + timedelta(minutes=30))]) == [
            (T0, T0 + timedelta(minutes=30))]


def test_unassigned_intervals_are_reconstructable_and_do_not_exclude_concurrent_work():
    from app.domains.tracking.engine import unassigned_intervals
    values = [segment("focus", 10, 20), segment("background", 15, 30)]
    gaps = unassigned_intervals(values, T0, T0 + timedelta(minutes=40), T0)
    assert gaps == [
        (T0, T0 + timedelta(minutes=10)),
        (T0 + timedelta(minutes=30), T0 + timedelta(minutes=40)),
    ]


def test_multiple_background_sessions_are_grossly_summed_but_unique_time_is_not():
    values = [segment("background", 0, 45), segment("background", 15, 60)]
    metrics = duration_metrics(values, T0, T0 + timedelta(hours=1), T0)
    assert metrics["backgroundSeconds"] == 90 * 60
    assert metrics["grossTrackedSeconds"] == 90 * 60
    assert metrics["uniqueElapsedSeconds"] == 60 * 60


def test_historical_correction_segments_require_timezone_aware_timestamps():
    with pytest.raises(ValueError, match="UTC offset"):
        HistoricalSegment(
            mode="focus",
            started_at=datetime(2026, 12, 7, 9),
            ended_at=datetime(2026, 12, 7, 10),
        )


def test_historical_correction_segments_normalize_to_utc():
    segment_value = HistoricalSegment(
        mode="focus",
        started_at=datetime.fromisoformat("2026-12-07T15:00:00+05:30"),
        ended_at=datetime.fromisoformat("2026-12-07T16:00:00+05:30"),
    )
    assert segment_value.started_at == T0 + timedelta(minutes=30)
    assert segment_value.ended_at == T0 + timedelta(minutes=90)



@pytest.mark.parametrize(("status", "action", "mode"), [
    ("focus", "resume", "focus"),
    ("focus", "set-mode", "focus"),
    ("background", "set-mode", "background"),
    ("paused", "pause", None),
    ("paused", "set-mode", "background"),
    ("completed", "pause", None),
    ("completed", "resume", "focus"),
    ("completed", "set-mode", "background"),
    ("completed", "complete", None),
    ("completed", "stop", None),
    ("unknown", "pause", None),
    ("focus", "unknown", None),
])
def test_invalid_transitions_are_rejected(status, action, mode):
    with pytest.raises(ValueError):
        validate_transition(status, action, mode)



def test_tracking_request_schemas_accept_shared_camel_case_contract():
    from uuid import uuid4
    from app.domains.tracking.schemas import FocusGroupMembers, SessionStart

    node_id, group_id, session_id = str(uuid4()), str(uuid4()), str(uuid4())
    payload = SessionStart.model_validate({
        "nodeId": node_id,
        "focusGroupId": group_id,
        "persistentBackground": True,
        "mode": "background",
    })
    assert payload.node_id == node_id
    assert payload.focus_group_id == group_id
    assert payload.persistent_background is True
    assert FocusGroupMembers.model_validate({"sessionIds": [session_id]}).session_ids == [session_id]



def test_unassigned_elapsed_is_zero_before_tracking_has_started():
    from app.domains.tracking.engine import unassigned_intervals

    metrics = duration_metrics([], T0, T0 + timedelta(hours=1), None)
    assert metrics["unassignedSeconds"] == 0
    assert unassigned_intervals([], T0, T0 + timedelta(hours=1), None) == []



def test_unassigned_elapsed_respects_tracking_start_boundary():
    from app.domains.tracking.engine import unassigned_intervals

    boundary = T0 + timedelta(minutes=20)
    end = T0 + timedelta(hours=1)
    metrics = duration_metrics([], T0, end, boundary)
    assert metrics["unassignedSeconds"] == 40 * 60
    assert unassigned_intervals([], T0, end, boundary) == [(boundary, end)]
