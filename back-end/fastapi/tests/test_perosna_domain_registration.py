"""Application registration smoke tests for the integrated PerOSna domains."""
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base
from app.main import app


def test_all_domain_routers_are_registered_under_api_v1():
    paths = {route.path for route in app.routes}
    expected = {
        "/api/v1/tracking/state",
        "/api/v1/planning/schedules",
        "/api/v1/recurrence/rules",
        "/api/v1/events",
        "/api/v1/timeline/actual",
        "/api/v1/timeline/planned",
        "/api/v1/reminders",
    }
    assert expected <= paths


def test_all_domain_models_are_registered_in_shared_metadata():
    expected = {
        "tracking_session_state",
        "tracking_session_segments",
        "tracking_focus_groups",
        "tracking_focus_group_memberships",
        "user_tracking_state",
        "tracking_session_corrections",
        "planning_schedules",
        "recurrence_rules",
        "task_occurrences",
        "domain_events",
        "reminders",
        "reminder_deliveries",
        "in_app_notifications",
        "reminder_requests",
    }
    assert expected <= set(Base.metadata.tables)


def test_cors_allows_idempotency_key_for_browser_mutations():
    cors = next(middleware for middleware in app.user_middleware if middleware.cls is CORSMiddleware)
    assert "Idempotency-Key" in cors.options["allow_headers"]
