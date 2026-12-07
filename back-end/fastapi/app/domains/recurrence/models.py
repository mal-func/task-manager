"""Recurrence definitions and materialized occurrence persistence models."""
from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _uuid() -> str:
    return str(uuid4())


class RecurrenceRule(Base):
    __tablename__ = "recurrence_rules"
    __table_args__ = (
        Index("ix_recurrence_rules_owner_node", "ownerId", "nodeId"),
        Index("ix_recurrence_rules_owner_status", "ownerId", "status"),
        UniqueConstraint("ownerId", "idempotencyKey", name="uq_recurrence_rule_request_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    node_id: Mapped[str] = mapped_column("nodeId", ForeignKey("memory_nodes.id", ondelete="CASCADE"), nullable=False)
    frequency: Mapped[str] = mapped_column(String(20), nullable=False)
    interval: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    by_weekday: Mapped[list[int] | None] = mapped_column("byWeekday", JSON)
    local_time: Mapped[str | None] = mapped_column("localTime", String(8))
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    start_date: Mapped[date] = mapped_column("startDate", Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column("endDate", Date)
    max_occurrences: Mapped[int | None] = mapped_column("maxOccurrences", Integer)
    duration_seconds: Mapped[int | None] = mapped_column("durationSeconds", Integer)
    reminder_offset_seconds: Mapped[int | None] = mapped_column("reminderOffsetSeconds", Integer)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    idempotency_key: Mapped[str | None] = mapped_column("idempotencyKey", String(128), nullable=True)
    request_hash: Mapped[str | None] = mapped_column("requestHash", String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class TaskOccurrence(Base):
    __tablename__ = "task_occurrences"
    __table_args__ = (
        UniqueConstraint("ownerId", "recurrenceRuleId", "occurrenceKey", name="uq_task_occurrence_rule_key"),
        Index("ix_task_occurrences_owner_start", "ownerId", "scheduledStartAt"),
        Index("ix_task_occurrences_owner_date", "ownerId", "scheduledDate"),
        Index("ix_task_occurrences_owner_node", "ownerId", "nodeId"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    recurrence_rule_id: Mapped[str | None] = mapped_column("recurrenceRuleId", ForeignKey("recurrence_rules.id", ondelete="CASCADE"), nullable=True)
    node_id: Mapped[str] = mapped_column("nodeId", ForeignKey("memory_nodes.id", ondelete="CASCADE"), nullable=False)
    schedule_id: Mapped[str | None] = mapped_column("scheduleId", ForeignKey("planning_schedules.id", ondelete="SET NULL"), nullable=True)
    occurrence_key: Mapped[str] = mapped_column("occurrenceKey", String(100), nullable=False)
    scheduled_date: Mapped[date | None] = mapped_column("scheduledDate", Date)
    scheduled_start_at: Mapped[datetime | None] = mapped_column("scheduledStartAt", DateTime(timezone=True))
    scheduled_end_at: Mapped[datetime | None] = mapped_column("scheduledEndAt", DateTime(timezone=True))
    deadline_at: Mapped[datetime | None] = mapped_column("deadlineAt", DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    completed_at: Mapped[datetime | None] = mapped_column("completedAt", DateTime(timezone=True))
    rescheduled_from_occurrence_id: Mapped[str | None] = mapped_column("rescheduledFromOccurrenceId", ForeignKey("task_occurrences.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
