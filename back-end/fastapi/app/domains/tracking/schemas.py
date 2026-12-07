from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field, field_validator

TrackingMode = Literal["focus", "background"]
TrackingStatus = Literal["focus", "background", "paused", "completed"]

class SessionStart(BaseModel):
    node_id: str | None = Field(default=None, min_length=36, max_length=36)
    title: str | None = Field(default=None, min_length=1, max_length=240)
    mode: TrackingMode = "focus"
    focus_group_id: str | None = Field(default=None, min_length=36, max_length=36)
    persistent_background: bool = False

class ResumeSession(BaseModel):
    mode: TrackingMode = "focus"

class FocusGroupCreate(BaseModel):
    title: str | None = Field(default=None, max_length=160)

class FocusGroupMembers(BaseModel):
    session_ids: list[str] = Field(min_length=1, max_length=100)

class HistoricalSegment(BaseModel):
    mode: TrackingMode
    started_at: datetime
    ended_at: datetime

    @field_validator("started_at", "ended_at")
    @classmethod
    def require_offset(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Historical segment timestamps must include a UTC offset.")
        return value.astimezone(timezone.utc)

class SessionCorrection(BaseModel):
    segments: list[HistoricalSegment] = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("reason")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("A correction reason is required.")
        return value
