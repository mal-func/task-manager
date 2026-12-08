"""Canonical event names shared by domain event producers."""
from enum import StrEnum


class EventType(StrEnum):
    NODE_CREATED = "node_created"
    NODE_UPDATED = "node_updated"
    NODE_COMPLETED = "node_completed"
    NODE_ARCHIVED = "node_archived"
    NODE_RESTORED = "node_restored"
    NODE_RECLASSIFIED = "node_reclassified"
    SCHEDULED = "scheduled"
    RESCHEDULED = "rescheduled"
    SCHEDULE_UPDATED = "schedule_updated"
    SCHEDULE_CANCELLED = "schedule_cancelled"
    DEADLINE_CHANGED = "deadline_changed"
    AVAILABILITY_CREATED = "availability_created"
    AVAILABILITY_UPDATED = "availability_updated"
    AVAILABILITY_CANCELLED = "availability_cancelled"
    RECURRENCE_CREATED = "recurrence_created"
    RECURRENCE_MODIFIED = "recurrence_modified"
    OCCURRENCE_GENERATED = "occurrence_generated"
    OCCURRENCE_STARTED = "occurrence_started"
    OCCURRENCE_COMPLETED = "occurrence_completed"
    OCCURRENCE_SKIPPED = "occurrence_skipped"
    OCCURRENCE_DISMISSED = "occurrence_dismissed"
    OCCURRENCE_OVERDUE = "occurrence_overdue"
    OCCURRENCE_RESCHEDULED = "occurrence_rescheduled"
    OCCURRENCE_UPDATED = "occurrence_updated"
    SESSION_STARTED = "session_started"
    SESSION_PAUSED = "session_paused"
    SESSION_RESUMED = "session_resumed"
    SESSION_MODE_CHANGED = "session_mode_changed"
    SESSION_COMPLETED = "session_completed"
    SESSION_STOPPED = "session_stopped"
    SESSION_CORRECTED = "session_corrected"
    SESSION_INACTIVITY_REVIEWED = "session_inactivity_reviewed"
    FOCUS_GROUP_CREATED = "focus_group_created"
    FOCUS_GROUP_CLOSED = "focus_group_closed"
    FOCUS_GROUP_MEMBERS_ADDED = "focus_group_members_added"
    FOCUS_GROUP_MEMBERS_REMOVED = "focus_group_members_removed"
    CONTEXT_RECORDED = "context_recorded"
    NEXT_STEP_UPDATED = "next_step_updated"
    RESOURCE_LINKED = "resource_linked"
    RELATIONSHIP_CREATED = "relationship_created"
    ITEM_OPENED = "item_opened"


TRACKING_EVENT_TYPES = frozenset({
    EventType.SESSION_STARTED.value, EventType.SESSION_PAUSED.value,
    EventType.SESSION_RESUMED.value, EventType.SESSION_MODE_CHANGED.value,
    EventType.SESSION_COMPLETED.value, EventType.SESSION_STOPPED.value,
    EventType.SESSION_CORRECTED.value, EventType.SESSION_INACTIVITY_REVIEWED.value,
    EventType.FOCUS_GROUP_CREATED.value, EventType.FOCUS_GROUP_CLOSED.value,
    EventType.FOCUS_GROUP_MEMBERS_ADDED.value, EventType.FOCUS_GROUP_MEMBERS_REMOVED.value,
})
