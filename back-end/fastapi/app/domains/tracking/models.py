from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class TrackingSessionState(Base):
    __tablename__ = "tracking_session_state"
    __table_args__ = (Index("ix_tracking_session_state_owner_status", "ownerId", "status"),)
    session_id: Mapped[str] = mapped_column("sessionId", ForeignKey("memory_sessions.id", ondelete="CASCADE"), primary_key=True)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    current_state_since: Mapped[datetime | None] = mapped_column("currentStateSince", DateTime(timezone=True))
    focus_group_id: Mapped[str | None] = mapped_column("focusGroupId", ForeignKey("tracking_focus_groups.id", ondelete="SET NULL"))
    persistent_background: Mapped[bool] = mapped_column("persistentBackground", default=False, nullable=False)
    inactivity_reviewed_at: Mapped[datetime | None] = mapped_column("inactivityReviewedAt", DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

class TrackingSegment(Base):
    __tablename__ = "tracking_session_segments"
    __table_args__ = (
        Index("ix_tracking_segments_owner_range", "ownerId", "startedAt", "endedAt"),
        Index("ix_tracking_segments_session_range", "sessionId", "startedAt"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str] = mapped_column("sessionId", ForeignKey("memory_sessions.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    started_at: Mapped[datetime] = mapped_column("startedAt", DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column("endedAt", DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime(timezone=True), server_default=func.now())

class FocusGroup(Base):
    __tablename__ = "tracking_focus_groups"
    __table_args__ = (Index("ix_tracking_focus_groups_owner_ended", "ownerId", "endedAt"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str | None] = mapped_column(String(160))
    started_at: Mapped[datetime] = mapped_column("startedAt", DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column("endedAt", DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column("createdAt", DateTime(timezone=True), server_default=func.now())

class FocusGroupMembership(Base):
    __tablename__ = "tracking_focus_group_memberships"
    __table_args__ = (
        Index("ix_tracking_membership_group_active", "focusGroupId", "leftAt"),
        Index("ix_tracking_membership_session_active", "sessionId", "leftAt"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), index=True)
    focus_group_id: Mapped[str] = mapped_column("focusGroupId", ForeignKey("tracking_focus_groups.id", ondelete="CASCADE"))
    session_id: Mapped[str] = mapped_column("sessionId", ForeignKey("memory_sessions.id", ondelete="CASCADE"))
    joined_at: Mapped[datetime] = mapped_column("joinedAt", DateTime(timezone=True), nullable=False)
    left_at: Mapped[datetime | None] = mapped_column("leftAt", DateTime(timezone=True))

class UserTrackingState(Base):
    __tablename__ = "user_tracking_state"
    user_id: Mapped[str] = mapped_column("userId", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    tracking_started_at: Mapped[datetime | None] = mapped_column("trackingStartedAt", DateTime(timezone=True))
    current_focus_group_id: Mapped[str | None] = mapped_column("currentFocusGroupId", ForeignKey("tracking_focus_groups.id", ondelete="SET NULL"))
    revision: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column("updatedAt", DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class TrackingEvent(Base):
    __tablename__ = "tracking_domain_events"
    __table_args__ = (
        UniqueConstraint("ownerId", "idempotencyKey", name="uq_tracking_event_idempotency"),
        Index("ix_tracking_events_owner_time", "ownerId", "occurredAt"),
        Index("ix_tracking_events_session_time", "sessionId", "occurredAt"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column("eventType", String(60), nullable=False)
    entity_type: Mapped[str] = mapped_column("entityType", String(40), nullable=False)
    entity_id: Mapped[str] = mapped_column("entityId", String(36), nullable=False)
    session_id: Mapped[str | None] = mapped_column("sessionId", ForeignKey("memory_sessions.id", ondelete="SET NULL"))
    occurred_at: Mapped[datetime] = mapped_column("occurredAt", DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column("recordedAt", DateTime(timezone=True), server_default=func.now())
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column("idempotencyKey", String(160))

class TrackingCorrection(Base):
    __tablename__ = "tracking_session_corrections"
    __table_args__ = (Index("ix_tracking_corrections_session_time", "sessionId", "correctedAt"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str] = mapped_column("sessionId", ForeignKey("memory_sessions.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    segments_json: Mapped[list] = mapped_column("segments", JSON, nullable=False)
    corrected_at: Mapped[datetime] = mapped_column("correctedAt", DateTime(timezone=True), nullable=False)
