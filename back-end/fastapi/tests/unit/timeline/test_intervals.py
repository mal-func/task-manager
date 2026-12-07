from datetime import datetime, timezone
from app.domains.timeline.actual_timeline import _union, _complement


def dt(hour):
    return datetime(2026, 12, 7, hour, tzinfo=timezone.utc)


def test_overlapping_intervals_are_preserved_by_union_for_unassigned_calculation():
    intervals = [(dt(9), dt(10)), (dt(9, ) if False else dt(9), dt(11)), (dt(12), dt(13))]
    assert _union(intervals) == [(dt(9), dt(11)), (dt(12), dt(13))]


def test_unassigned_is_complement_of_assigned_interval_union():
    assert _complement([(dt(9), dt(10)), (dt(9, ), dt(11))], dt(8), dt(12)) == [
        (dt(8), dt(9)), (dt(11), dt(12))]
