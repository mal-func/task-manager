"""Test adapter for the Agent 3 recorder contract before its PR is integrated."""
import sys
from types import ModuleType, SimpleNamespace
from uuid import uuid4

import pytest


RECORDED_DOMAIN_EVENTS = []


async def record_event(db, **values):
    key = values.get("idempotency_key")
    if key:
        existing = await get_by_idempotency_key(db, values["owner_id"], key)
        if existing:
            return existing
    event = SimpleNamespace(
        id=str(uuid4()),
        owner_id=values["owner_id"],
        event_type=values["event_type"],
        entity_type=values["entity_type"],
        entity_id=values["entity_id"],
        session_id=values.get("session_id"),
        occurred_at=values["occurred_at"],
        metadata_json=values.get("metadata") or {},
        idempotency_key=key,
    )
    RECORDED_DOMAIN_EVENTS.append(event)
    return event


async def get_by_idempotency_key(db, owner_id, key):
    return next(
        (
            event
            for event in RECORDED_DOMAIN_EVENTS
            if event.owner_id == owner_id and event.idempotency_key == key
        ),
        None,
    )


events_package = ModuleType("app.domains.events")
events_package.__path__ = []
recorder_module = ModuleType("app.domains.events.recorder")
recorder_module.record_event = record_event
repository_module = ModuleType("app.domains.events.repository")
repository_module.get_by_idempotency_key = get_by_idempotency_key
sys.modules["app.domains.events"] = events_package
sys.modules["app.domains.events.recorder"] = recorder_module
sys.modules["app.domains.events.repository"] = repository_module


@pytest.fixture
def recorded_domain_events():
    RECORDED_DOMAIN_EVENTS.clear()
    return RECORDED_DOMAIN_EVENTS
