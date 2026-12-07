"""Planning domain persistence models. Imported explicitly by domain integration."""
from datetime import datetime, date
from uuid import uuid4

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _uuid() -> str:
    return str(uuid4())


class PlanningSchedule(Base):
    __tablename__ = "planning_schedules"
    __table_args__ = (
        Index("ix_planning_schedules_owner_window", "ownerId", "plannedStartAt", "plannedEndAt"),
        Index("ix_planning_schedules_owner_node", "ownerId", "nodeId"),
        Index("ix_planning_schedules_owner_deadline", "ownerId", "deadlineAt"),
        UniqueConstraint("ownerId", "idempotencyKey", name="uq_planning_schedule_request_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    node_id: Mapped[str | None] = mapped_column("nodeId", ForeignKey("memory_nodes.id", ondelete="CASCADE"), nullable=True)
    schedule_kind: Mapped[str] = mapped_column("scheduleKind", String(24), nullable=False)
    planned_start_at: Mapped[datetime | None] = mapped_column("plannedStartAt", DateTime(timezone=True))
    planned_end_at: Mapped[datetime | None] = mapped_column("plannedEndAt", DateTime(timezone=True))
    planned_start_date: Mapped[date | None] = mapped_column("plannedStartDate", Date)
    planned_end_date: Mapped[date | None] = mapped_column("plannedEndDate", Date)
    deadline_at: Mapped[datetime | None] = mapped_column("deadlineAt", DateTime(timezone=True))
    target_duration_seconds: Mapped[int | None] = mapped_column("targetDurationSeconds", Integer)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    idempotency_key: Mapped[str | None] = mapped_column("idempotencyKey", String(128), nullable=True)
    request_hash: Mapped[str | None] = mapped_column("requestHash", String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
