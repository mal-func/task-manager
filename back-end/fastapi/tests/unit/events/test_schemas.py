from datetime import datetime, timezone
import pytest
from pydantic import ValidationError
from app.domains.events.schemas import EventCreate


def test_event_create_normalizes_occurred_at_to_utc():
    event = EventCreate.model_validate({
        "eventType": "session_corrected", "entityType": "session", "entityId": "session-1",
        "occurredAt": "2026-12-07T15:00:00+05:30", "metadata": {"reason": "fix"},
    })
    assert event.occurred_at == datetime(2026, 12, 7, 9, 30, tzinfo=timezone.utc)


def test_event_create_rejects_naive_occurred_at():
    with pytest.raises(ValidationError):
        EventCreate.model_validate({
            "eventType": "node_created", "entityType": "node", "entityId": "node-1",
            "occurredAt": "2026-12-07T09:30:00", 
        })


def test_event_create_rejects_unexpected_fields():
    with pytest.raises(ValidationError):
        EventCreate.model_validate({
            "eventType": "node_created", "entityType": "node", "entityId": "node-1",
            "occurredAt": "2026-12-07T09:30:00Z", "ownerId": "spoofed-user",
        })
