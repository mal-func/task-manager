"""Create PerOSna tracking, planning, recurrence, event and reminder domains.

Revision ID: 0004_perosna_domains
Revises: 0003_session_timer_state
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.dialects import mysql

revision = "0004_perosna_domains"
down_revision = "0003_session_timer_state"
branch_labels = None
depends_on = None


def upgrade():
    # Match the exact users.id type, including MySQL charset/collation, as
    # revision 0002 does. MySQL requires FK string columns to be identical.
    bind = op.get_bind()
    users_columns = inspect(bind).get_columns("users")
    user_id_column = next(column for column in users_columns if column["name"] == "id")
    user_id_type = user_id_column["type"]
    if bind.dialect.name == "mysql":
        # SQLAlchemy's MySQL inspector may omit a column-level collation from
        # the reflected VARCHAR type. MySQL requires FK string columns to use
        # the same charset/collation as the referenced users.id column.
        details = next(
            row for row in bind.exec_driver_sql("SHOW FULL COLUMNS FROM users").mappings()
            if row["Field"] == "id"
        )
        collation = details["Collation"]
        if collation:
            charset = collation.split("_", 1)[0]
            length = getattr(user_id_type, "length", 36) or 36
            sql_type = details["Type"].lower()
            if sql_type.startswith("char(") and not sql_type.startswith("varchar("):
                user_id_type = mysql.CHAR(length, charset=charset, collation=collation)
            else:
                user_id_type = mysql.VARCHAR(length, charset=charset, collation=collation)

    op.create_table(
        "tracking_focus_groups",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(160), nullable=True),
        sa.Column("startedAt", sa.DateTime(timezone=True), nullable=False),
        sa.Column("endedAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_tracking_focus_groups_ownerId", "tracking_focus_groups", ["ownerId"])
    op.create_index("ix_tracking_focus_groups_owner_ended", "tracking_focus_groups", ["ownerId", "endedAt"])

    op.create_table(
        "tracking_session_state",
        sa.Column("sessionId", sa.String(36), sa.ForeignKey("memory_sessions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("currentStateSince", sa.DateTime(timezone=True), nullable=True),
        sa.Column("focusGroupId", sa.String(36), sa.ForeignKey("tracking_focus_groups.id", ondelete="SET NULL"), nullable=True),
        sa.Column("persistentBackground", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("inactivityReviewedAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_tracking_session_state_ownerId", "tracking_session_state", ["ownerId"])
    op.create_index("ix_tracking_session_state_owner_status", "tracking_session_state", ["ownerId", "status"])

    op.create_table(
        "tracking_session_segments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sessionId", sa.String(36), sa.ForeignKey("memory_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("startedAt", sa.DateTime(timezone=True), nullable=False),
        sa.Column("endedAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("createdAt", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_tracking_session_segments_ownerId", "tracking_session_segments", ["ownerId"])
    op.create_index("ix_tracking_session_segments_sessionId", "tracking_session_segments", ["sessionId"])
    op.create_index("ix_tracking_segments_owner_range", "tracking_session_segments", ["ownerId", "startedAt", "endedAt"])
    op.create_index("ix_tracking_segments_session_range", "tracking_session_segments", ["sessionId", "startedAt"])

    op.create_table(
        "tracking_focus_group_memberships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("focusGroupId", sa.String(36), sa.ForeignKey("tracking_focus_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sessionId", sa.String(36), sa.ForeignKey("memory_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("joinedAt", sa.DateTime(timezone=True), nullable=False),
        sa.Column("leftAt", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_tracking_focus_group_memberships_ownerId", "tracking_focus_group_memberships", ["ownerId"])
    op.create_index("ix_tracking_membership_group_active", "tracking_focus_group_memberships", ["focusGroupId", "leftAt"])
    op.create_index("ix_tracking_membership_session_active", "tracking_focus_group_memberships", ["sessionId", "leftAt"])

    op.create_table(
        "user_tracking_state",
        sa.Column("userId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("trackingStartedAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("currentFocusGroupId", sa.String(36), sa.ForeignKey("tracking_focus_groups.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updatedAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "tracking_session_corrections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sessionId", sa.String(36), sa.ForeignKey("memory_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("segments", sa.JSON(), nullable=False),
        sa.Column("correctedAt", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_tracking_session_corrections_ownerId", "tracking_session_corrections", ["ownerId"])
    op.create_index("ix_tracking_session_corrections_sessionId", "tracking_session_corrections", ["sessionId"])
    op.create_index("ix_tracking_corrections_session_time", "tracking_session_corrections", ["sessionId", "correctedAt"])

    op.create_table(
        "planning_schedules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nodeId", sa.String(36), sa.ForeignKey("memory_nodes.id", ondelete="CASCADE"), nullable=True),
        sa.Column("scheduleKind", sa.String(24), nullable=False),
        sa.Column("plannedStartAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("plannedEndAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("plannedStartDate", sa.Date(), nullable=True),
        sa.Column("plannedEndDate", sa.Date(), nullable=True),
        sa.Column("deadlineAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("targetDurationSeconds", sa.Integer(), nullable=True),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("idempotencyKey", sa.String(128), nullable=True),
        sa.Column("requestHash", sa.String(64), nullable=True),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updatedAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("ownerId", "idempotencyKey", name="uq_planning_schedule_request_key"),
    )
    op.create_index("ix_planning_schedules_owner_window", "planning_schedules", ["ownerId", "plannedStartAt", "plannedEndAt"])
    op.create_index("ix_planning_schedules_owner_node", "planning_schedules", ["ownerId", "nodeId"])
    op.create_index("ix_planning_schedules_owner_deadline", "planning_schedules", ["ownerId", "deadlineAt"])

    op.create_table(
        "recurrence_rules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nodeId", sa.String(36), sa.ForeignKey("memory_nodes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("frequency", sa.String(20), nullable=False),
        sa.Column("interval", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("byWeekday", sa.JSON(), nullable=True),
        sa.Column("localTime", sa.String(8), nullable=True),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("startDate", sa.Date(), nullable=False),
        sa.Column("endDate", sa.Date(), nullable=True),
        sa.Column("maxOccurrences", sa.Integer(), nullable=True),
        sa.Column("durationSeconds", sa.Integer(), nullable=True),
        sa.Column("reminderOffsetSeconds", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("idempotencyKey", sa.String(128), nullable=True),
        sa.Column("requestHash", sa.String(64), nullable=True),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updatedAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("ownerId", "idempotencyKey", name="uq_recurrence_rule_request_key"),
    )
    op.create_index("ix_recurrence_rules_owner_node", "recurrence_rules", ["ownerId", "nodeId"])
    op.create_index("ix_recurrence_rules_owner_status", "recurrence_rules", ["ownerId", "status"])

    op.create_table(
        "task_occurrences",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recurrenceRuleId", sa.String(36), sa.ForeignKey("recurrence_rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nodeId", sa.String(36), sa.ForeignKey("memory_nodes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scheduleId", sa.String(36), sa.ForeignKey("planning_schedules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("occurrenceKey", sa.String(100), nullable=False),
        sa.Column("scheduledDate", sa.Date(), nullable=True),
        sa.Column("scheduledStartAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scheduledEndAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deadlineAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("completedAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rescheduledFromOccurrenceId", sa.String(36), sa.ForeignKey("task_occurrences.id", ondelete="SET NULL"), nullable=True),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updatedAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("ownerId", "recurrenceRuleId", "occurrenceKey", name="uq_task_occurrence_rule_key"),
    )
    op.create_index("ix_task_occurrences_owner_start", "task_occurrences", ["ownerId", "scheduledStartAt"])
    op.create_index("ix_task_occurrences_owner_date", "task_occurrences", ["ownerId", "scheduledDate"])
    op.create_index("ix_task_occurrences_owner_node", "task_occurrences", ["ownerId", "nodeId"])

    op.create_table(
        "reminders",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("occurrenceId", sa.String(36), sa.ForeignKey("task_occurrences.id", ondelete="CASCADE"), nullable=True),
        sa.Column("scheduleId", sa.String(36), sa.ForeignKey("planning_schedules.id", ondelete="CASCADE"), nullable=True),
        sa.Column("fireAt", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("snoozedUntil", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deliveryChannel", sa.String(30), nullable=False),
        sa.Column("idempotencyKey", sa.String(160), nullable=True),
        sa.Column("deliveryRevision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updatedAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("(occurrenceId IS NOT NULL) <> (scheduleId IS NOT NULL)", name="ck_reminder_exactly_one_target"),
        sa.UniqueConstraint("ownerId", "idempotencyKey", name="uq_reminder_owner_idempotency"),
    )
    op.create_index("ix_reminders_owner_status_fire", "reminders", ["ownerId", "status", "fireAt"])
    op.create_index("ix_reminders_owner_occurrence", "reminders", ["ownerId", "occurrenceId"])
    op.create_index("ix_reminders_owner_schedule", "reminders", ["ownerId", "scheduleId"])

    op.create_table(
        "reminder_deliveries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reminderId", sa.String(36), sa.ForeignKey("reminders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(30), nullable=False),
        sa.Column("deliveryKey", sa.String(220), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lastAttemptAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retryAfterAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deliveredAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("errorCode", sa.String(100), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("deliveryKey", name="uq_reminder_delivery_key"),
    )
    op.create_index("ix_reminder_deliveries_owner_status_retry", "reminder_deliveries", ["ownerId", "status", "retryAfterAt"])
    op.create_index("ix_reminder_deliveries_reminder", "reminder_deliveries", ["reminderId"])

    op.create_table(
        "in_app_notifications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reminderId", sa.String(36), sa.ForeignKey("reminders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("deliveryKey", sa.String(220), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("readAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dismissedAt", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("deliveryKey", name="uq_in_app_notification_delivery_key"),
    )
    op.create_index("ix_in_app_notifications_owner_created", "in_app_notifications", ["ownerId", "createdAt"])
    op.create_index("ix_in_app_notifications_owner_read", "in_app_notifications", ["ownerId", "readAt"])

    op.create_table(
        "reminder_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reminderId", sa.String(36), sa.ForeignKey("reminders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idempotencyKey", sa.String(128), nullable=False),
        sa.Column("operation", sa.String(20), nullable=False),
        sa.Column("requestHash", sa.String(64), nullable=False),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("ownerId", "idempotencyKey", name="uq_reminder_request_owner_key"),
    )
    op.create_index("ix_reminder_requests_reminder", "reminder_requests", ["reminderId"])

    op.create_table(
        "domain_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ownerId", user_id_type.copy(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("eventType", sa.String(80), nullable=False),
        sa.Column("entityType", sa.String(40), nullable=False),
        sa.Column("entityId", sa.String(36), nullable=False),
        sa.Column("nodeId", sa.String(36), sa.ForeignKey("memory_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sessionId", sa.String(36), sa.ForeignKey("memory_sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("occurrenceId", sa.String(36), nullable=True),
        sa.Column("occurredAt", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recordedAt", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("idempotencyKey", sa.String(160), nullable=True),
        sa.UniqueConstraint("ownerId", "idempotencyKey", name="uq_domain_events_owner_idempotency"),
    )
    op.create_index("ix_domain_events_owner_time", "domain_events", ["ownerId", "occurredAt"])
    op.create_index("ix_domain_events_entity_time", "domain_events", ["ownerId", "entityType", "entityId", "occurredAt"])
    op.create_index("ix_domain_events_node_time", "domain_events", ["ownerId", "nodeId", "occurredAt"])
    op.create_index("ix_domain_events_session_time", "domain_events", ["ownerId", "sessionId", "occurredAt"])


def downgrade():
    op.drop_table("domain_events")
    op.drop_table("reminder_requests")
    op.drop_table("in_app_notifications")
    op.drop_table("reminder_deliveries")
    op.drop_table("reminders")
    op.drop_table("task_occurrences")
    op.drop_table("recurrence_rules")
    op.drop_table("planning_schedules")
    op.drop_table("tracking_session_corrections")
    op.drop_table("user_tracking_state")
    op.drop_table("tracking_focus_group_memberships")
    op.drop_table("tracking_session_segments")
    op.drop_table("tracking_session_state")
    op.drop_table("tracking_focus_groups")
