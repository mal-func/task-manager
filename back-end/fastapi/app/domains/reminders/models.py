"""Reminder definitions and durable delivery/notification records.

All reminder timestamps are UTC instants. UTCDateTime restores timezone information
when drivers (notably SQLite and MySQL DATETIME) return naive datetime objects.
"""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.mysql import DATETIME as MySQLDateTime
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.database import Base
from app.models import User  # noqa: F401
# Register referenced domain tables in shared metadata before Alembic/create_all inspects it.
from app.domains.planning.models import PlanningSchedule  # noqa: F401
from app.domains.recurrence.models import TaskOccurrence  # noqa: F401


class UTCDateTime(TypeDecorator):
    """Normalize timestamps to aware UTC at both SQLAlchemy persistence boundaries."""

    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "mysql":
            return dialect.type_descriptor(MySQLDateTime(fsp=6))
        return dialect.type_descriptor(DateTime(timezone=True))

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc).astimezone(timezone.utc).replace(tzinfo=None)
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


def _uuid() -> str:
    return str(uuid4())


class Reminder(Base):
    __tablename__ = "reminders"
    __table_args__ = (
        Index("ix_reminders_owner_status_fire", "ownerId", "status", "fireAt"),
        Index("ix_reminders_owner_occurrence", "ownerId", "occurrenceId"),
        Index("ix_reminders_owner_schedule", "ownerId", "scheduleId"),
        CheckConstraint(
            "(occurrenceId IS NOT NULL) <> (scheduleId IS NOT NULL)",
            name="ck_reminder_exactly_one_target",
        ),
        UniqueConstraint("ownerId", "idempotencyKey", name="uq_reminder_owner_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    occurrence_id: Mapped[str | None] = mapped_column("occurrenceId", ForeignKey("task_occurrences.id", ondelete="CASCADE"), nullable=True)
    schedule_id: Mapped[str | None] = mapped_column("scheduleId", ForeignKey("planning_schedules.id", ondelete="CASCADE"), nullable=True)
    fire_at: Mapped[datetime] = mapped_column("fireAt", UTCDateTime(), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="scheduled")
    snoozed_until: Mapped[datetime | None] = mapped_column("snoozedUntil", UTCDateTime())
    delivery_channel: Mapped[str] = mapped_column("deliveryChannel", String(30), nullable=False, default="in_app")
    idempotency_key: Mapped[str | None] = mapped_column("idempotencyKey", String(160))
    delivery_revision: Mapped[int] = mapped_column("deliveryRevision", Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column("createdAt", UTCDateTime(), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column("updatedAt", UTCDateTime(), nullable=False, server_default=func.now(), onupdate=func.now())


class ReminderDelivery(Base):
    __tablename__ = "reminder_deliveries"
    __table_args__ = (
        UniqueConstraint("deliveryKey", name="uq_reminder_delivery_key"),
        Index("ix_reminder_deliveries_owner_status_retry", "ownerId", "status", "retryAfterAt"),
        Index("ix_reminder_deliveries_reminder", "reminderId"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reminder_id: Mapped[str] = mapped_column("reminderId", ForeignKey("reminders.id", ondelete="CASCADE"), nullable=False)
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    delivery_key: Mapped[str] = mapped_column("deliveryKey", String(220), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_attempt_at: Mapped[datetime | None] = mapped_column("lastAttemptAt", UTCDateTime())
    retry_after_at: Mapped[datetime | None] = mapped_column("retryAfterAt", UTCDateTime())
    delivered_at: Mapped[datetime | None] = mapped_column("deliveredAt", UTCDateTime())
    error_code: Mapped[str | None] = mapped_column("errorCode", String(100))
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column("createdAt", UTCDateTime(), nullable=False, server_default=func.now())


class InAppNotification(Base):
    __tablename__ = "in_app_notifications"
    __table_args__ = (
        UniqueConstraint("deliveryKey", name="uq_in_app_notification_delivery_key"),
        Index("ix_in_app_notifications_owner_created", "ownerId", "createdAt"),
        Index("ix_in_app_notifications_owner_read", "ownerId", "readAt"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reminder_id: Mapped[str] = mapped_column("reminderId", ForeignKey("reminders.id", ondelete="CASCADE"), nullable=False)
    delivery_key: Mapped[str] = mapped_column("deliveryKey", String(220), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column("createdAt", UTCDateTime(), nullable=False, server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column("readAt", UTCDateTime())
    dismissed_at: Mapped[datetime | None] = mapped_column("dismissedAt", UTCDateTime())


class ReminderRequest(Base):
    """Owner-scoped idempotency record for an HTTP create or snooze request."""

    __tablename__ = "reminder_requests"
    __table_args__ = (
        UniqueConstraint("ownerId", "idempotencyKey", name="uq_reminder_request_owner_key"),
        Index("ix_reminder_requests_reminder", "reminderId"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reminder_id: Mapped[str] = mapped_column("reminderId", ForeignKey("reminders.id", ondelete="CASCADE"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column("idempotencyKey", String(128), nullable=False)
    operation: Mapped[str] = mapped_column(String(20), nullable=False)
    request_hash: Mapped[str] = mapped_column("requestHash", String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column("createdAt", UTCDateTime(), nullable=False, server_default=func.now())
