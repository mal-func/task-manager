"""Append-only event persistence model.

The matching domain_events table is created by the integration-owned migration.
"""
from datetime import datetime
from uuid import uuid4
from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, UniqueConstraint, func, event
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class DomainEvent(Base):
    __tablename__ = "domain_events"
    __table_args__ = (
        UniqueConstraint("ownerId", "idempotencyKey", name="uq_domain_events_owner_idempotency"),
        Index("ix_domain_events_owner_time", "ownerId", "occurredAt"),
        Index("ix_domain_events_entity_time", "ownerId", "entityType", "entityId", "occurredAt"),
        Index("ix_domain_events_node_time", "ownerId", "nodeId", "occurredAt"),
        Index("ix_domain_events_session_time", "ownerId", "sessionId", "occurredAt"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column("ownerId", ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column("eventType", String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column("entityType", String(40), nullable=False)
    entity_id: Mapped[str] = mapped_column("entityId", String(36), nullable=False)
    node_id: Mapped[str | None] = mapped_column("nodeId", ForeignKey("memory_nodes.id", ondelete="SET NULL"))
    session_id: Mapped[str | None] = mapped_column("sessionId", ForeignKey("memory_sessions.id", ondelete="SET NULL"))
    occurrence_id: Mapped[str | None] = mapped_column("occurrenceId", String(36))
    occurred_at: Mapped[datetime] = mapped_column("occurredAt", DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column("recordedAt", DateTime(timezone=True), nullable=False, server_default=func.now())
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column("idempotencyKey", String(160))


def _immutable(_mapper, _connection, _target):
    raise ValueError("Domain events are append-only; record a compensating event instead")


event.listen(DomainEvent, "before_update", _immutable)
event.listen(DomainEvent, "before_delete", _immutable)
