from datetime import datetime, timezone
import pytest
from app.domains.events.recorder import utc


def test_event_timestamp_is_normalized_to_utc():
    value = datetime.fromisoformat("2026-12-07T15:00:00+05:30")
    assert utc(value) == datetime(2026, 12, 7, 9, 30, tzinfo=timezone.utc)


def test_event_timestamp_rejects_naive_datetime():
    with pytest.raises(ValueError):
        utc(datetime(2026, 12, 7, 9, 30))
