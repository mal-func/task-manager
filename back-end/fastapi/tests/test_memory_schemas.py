from datetime import datetime, timezone
from pydantic import ValidationError
import pytest

from app.schemas import MemoryNodeCreate, MemoryNodeUpdate, MemoryRelationshipCreate, MemorySessionCreate, MemorySessionUpdate
from app.routers.memory import hierarchy_link_error


def test_memory_nodes_accept_unplanned_custom_types():
    node = MemoryNodeCreate(type="instrument", title="Acoustic guitar")
    assert node.type == "instrument"
    assert node.properties == {}


def test_memory_nodes_can_be_unclassified():
    node = MemoryNodeCreate(title="An idea I want to remember")
    assert node.type == "thing"


def test_memory_node_update_rejects_blank_titles():
    with pytest.raises(ValidationError):
        MemoryNodeUpdate(title="   ")


def test_relationships_require_a_meaningful_type():
    with pytest.raises(ValidationError):
        MemoryRelationshipCreate(
            source_id="a" * 36,
            target_id="b" * 36,
            type="   ",
        )


def test_sessions_capture_reentry_context():
    session = MemorySessionCreate(
        node_id="a" * 36,
        title="Read chapter 3",
        started_at=datetime.now(timezone.utc),
        context_before="I was comparing phase portraits.",
    )
    assert session.context_before == "I was comparing phase portraits."


def test_saved_session_context_can_be_edited():
    update = MemorySessionUpdate(
        context_before="I was comparing two theories.",
        notes="Reviewed the arguments.",
        next_step="Continue with the limitations section.",
    )
    assert update.context_before == "I was comparing two theories."
    assert update.next_step == "Continue with the limitations section."


def test_hierarchy_allows_one_parent_and_rejects_a_second():
    parents = {"topic": "subject"}
    assert hierarchy_link_error("activity", "topic", parents) is None
    assert hierarchy_link_error("topic", "another-subject", parents) == (
        "An item can have only one primary place in the hierarchy."
    )


def test_hierarchy_rejects_cycles():
    parents = {"subject": "area", "topic": "subject"}
    assert hierarchy_link_error("area", "topic", parents) == (
        "This hierarchy connection would create a cycle."
    )
