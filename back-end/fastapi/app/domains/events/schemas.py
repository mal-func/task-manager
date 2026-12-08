"""Public event request/response contracts."""
from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EventCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")
    event_type: str = Field(alias="eventType", min_length=1, max_length=80)
    entity_type: str = Field(alias="entityType", min_length=1, max_length=40)
    entity_id: str = Field(alias="entityId", min_length=1, max_length=36)
    node_id: str | None = Field(default=None, alias="nodeId", max_length=36)
    session_id: str | None = Field(default=None, alias="sessionId", max_length=36)
    occurrence_id: str | None = Field(default=None, alias="occurrenceId", max_length=36)
    occurred_at: datetime = Field(alias="occurredAt")
    metadata: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, alias="idempotencyKey", max_length=160)

    @field_validator("occurred_at")
    @classmethod
    def require_offset(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurredAt must include an explicit UTC offset")
        return value.astimezone(timezone.utc)

    @field_validator("event_type", "entity_type", "entity_id")
    @classmethod
    def trim_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be blank")
        return value


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    id: str
    user_id: str = Field(alias="owner_id")
    event_type: str
    entity_type: str
    entity_id: str
    node_id: str | None
    session_id: str | None
    occurrence_id: str | None
    occurred_at: datetime
    recorded_at: datetime
    metadata: dict = Field(alias="metadata_json")
    idempotency_key: str | None


class EventRange(BaseModel):
    from_at: datetime = Field(alias="from")
    to_at: datetime = Field(alias="to")

    @model_validator(mode="after")
    def validate_range(self):
        for value in (self.from_at, self.to_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Range boundaries must include UTC offsets")
        if self.to_at <= self.from_at:
            raise ValueError("to must be later than from")
        return self
