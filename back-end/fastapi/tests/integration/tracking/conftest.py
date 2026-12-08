"""Test adapter for Agent 3's recorder contract before its PR is integrated."""
import sys
from types import ModuleType, SimpleNamespace
from uuid import uuid4

import pytest


@pytest.fixture(autouse=True)
def tracking_event_recorder(monkeypatch):
    recorded_events = []
    try:
        from app.domains.events import recorder as recorder_module
        from app.domains.events import repository as repository_module
    except ImportError:
        # PR #7 can run independently before the canonical events domain is on
        # its base. This adapter is deliberately test-only and disappears once
        # the real dependency is available.
        async def record_event(db, **values):
            key = values.get("idempotency_key")
            if key:
                existing = await get_by_idempotency_key(db, values["owner_id"], key)
                if existing:
                    return existing
            event = SimpleNamespace(
                id=str(uuid4()), owner_id=values["owner_id"],
                event_type=values["event_type"], entity_type=values["entity_type"],
                entity_id=values["entity_id"], session_id=values.get("session_id"),
                occurred_at=values["occurred_at"],
                metadata_json=values.get("metadata") or {}, idempotency_key=key,
            )
            recorded_events.append(event)
            return event

        async def get_by_idempotency_key(db, owner_id, key):
            return next((event for event in recorded_events
                if event.owner_id == owner_id and event.idempotency_key == key), None)

        events_package = ModuleType("app.domains.events")
        events_package.__path__ = []
        recorder_module = ModuleType("app.domains.events.recorder")
        recorder_module.record_event = record_event
        repository_module = ModuleType("app.domains.events.repository")
        repository_module.get_by_idempotency_key = get_by_idempotency_key
        monkeypatch.setitem(sys.modules, "app.domains.events", events_package)
        monkeypatch.setitem(sys.modules, "app.domains.events.recorder", recorder_module)
        monkeypatch.setitem(sys.modules, "app.domains.events.repository", repository_module)
    else:
        canonical_record_event = recorder_module.record_event

        async def capture_canonical_event(db, **values):
            event = await canonical_record_event(db, **values)
            # Capture a detached value snapshot: service commits expire ORM
            # instances by default, and tests inspect the event audit afterward.
            recorded_events.append(SimpleNamespace(
                id=event.id,
                owner_id=event.owner_id,
                event_type=event.event_type,
                entity_type=event.entity_type,
                entity_id=event.entity_id,
                session_id=event.session_id,
                occurred_at=event.occurred_at,
                metadata_json=event.metadata_json,
                idempotency_key=event.idempotency_key,
            ))
            return event

        monkeypatch.setattr(recorder_module, "record_event", capture_canonical_event)

    return recorded_events

@pytest.fixture
def recorded_domain_events(tracking_event_recorder):
    return tracking_event_recorder
