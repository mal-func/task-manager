from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TrackingMode = Literal["focus", "background"]
TrackingStatus = Literal["focus", "background", "paused", "completed"]


class SessionStart(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    node_id: str | None = Field(default=None, alias="nodeId", min_length=36, max_length=36)
    title: str | None = Field(default=None, min_length=1, max_length=240)
    mode: TrackingMode = "focus"
    focus_group_id: str | None = Field(default=None, alias="focusGroupId", min_length=36, max_length=36)
    persistent_background: bool = Field(default=False, alias="persistentBackground")

    @field_validator("title")
    @classmethod
    def trim_title(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("A session title cannot be blank.")
        return value


class ResumeSession(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    mode: TrackingMode = "focus"


class FocusGroupCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    title: str | None = Field(default=None, max_length=160)

    @field_validator("title")
    @classmethod
    def trim_title(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("A focus group title cannot be blank.")
        return value


class FocusGroupMembers(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    session_ids: list[str] = Field(alias="sessionIds", min_length=1, max_length=100)


class HistoricalSegment(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    mode: TrackingMode
    started_at: datetime = Field(alias="startedAt")
    ended_at: datetime = Field(alias="endedAt")

    @field_validator("started_at", "ended_at")
    @classmethod
    def require_offset(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Historical segment timestamps must include a UTC offset.")
        return value.astimezone(timezone.utc)

    @field_validator("ended_at")
    @classmethod
    def require_positive_interval(cls, value: datetime, info) -> datetime:
        start = info.data.get("started_at")
        if start is not None and value <= start:
            raise ValueError("A corrected segment must end after it starts.")
        return value


class SessionCorrection(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    segments: list[HistoricalSegment] = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("reason")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("A correction reason is required.")
        return value
