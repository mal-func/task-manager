from datetime import datetime, timezone
from app.domains.timeline.actual_timeline import _union, _complement, _unassigned_gaps
from app.domains.timeline.planning_timeline import collect_descendants


def dt(hour):
    return datetime(2026, 12, 7, hour, tzinfo=timezone.utc)


def test_union_merges_overlapping_and_adjacent_segments():
    assert _union([(dt(9), dt(10)), (dt(9), dt(11)), (dt(11), dt(12)), (dt(13), dt(14))]) == [
        (dt(9), dt(12)), (dt(13), dt(14))]


def test_unassigned_is_complement_of_assigned_interval_union():
    assert _complement([(dt(9), dt(10)), (dt(9), dt(11))], dt(8), dt(12)) == [
        (dt(8), dt(9)), (dt(11), dt(12))]


def test_descendants_follow_only_explicit_primary_hierarchy_edges():
    edges = [
        ("part of", "activity", "research"),
        ("contains", "research", "task"),
        ("related to", "music", "research"),
        ("related to", "research", "career"),
    ]
    assert collect_descendants("research", {"research", "activity", "task", "music", "career"}, edges) == {
        "research", "activity", "task"}


def test_unknown_tracking_start_boundary_produces_no_unassigned_intervals():
    assigned = [(dt(9), dt(10))]
    assert _unassigned_gaps(assigned, None, dt(8), dt(12)) == []


def test_unassigned_intervals_begin_at_known_tracking_start_boundary():
    assert _unassigned_gaps([], dt(9), dt(8), dt(12)) == [(dt(9), dt(12))]
