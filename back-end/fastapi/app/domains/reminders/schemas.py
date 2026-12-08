"""HTTP schemas for reminders; timestamps must be explicit instants."""
from datetime import datetime, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class APIModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class ReminderCreate(APIModel):
    occurrence_id: str | None = Field(default=None, min_length=36, max_length=36)
    schedule_id: str | None = Field(default=None, min_length=36, max_length=36)
    fire_at: datetime | None = None
    offset_seconds: int | None = Field(default=None, ge=0, le=31_536_000)
    timezone: str = "UTC"
    delivery_channel: Literal["in_app"] = "in_app"

    @model_validator(mode="after")
    def validate_target_and_time(self):
        if (self.occurrence_id is None) == (self.schedule_id is None):
            raise ValueError("Provide exactly one of occurrenceId or scheduleId")
        if (self.fire_at is None) == (self.offset_seconds is None):
            raise ValueError("Provide exactly one of fireAt or offsetSeconds")
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError:
            raise ValueError("timezone must be a valid IANA timezone") from None
        if self.fire_at is not None:
            if self.fire_at.tzinfo is None:
                raise ValueError("fireAt must include an explicit UTC offset")
            self.fire_at = self.fire_at.astimezone(timezone.utc)
        return self


class ReminderSnooze(APIModel):
    snooze_until: datetime | None = None
    duration_seconds: int | None = Field(default=None, ge=60, le=2_592_000)

    @model_validator(mode="after")
    def validate_snooze(self):
        if (self.snooze_until is None) == (self.duration_seconds is None):
            raise ValueError("Provide exactly one of snoozeUntil or durationSeconds")
        if self.snooze_until is not None:
            if self.snooze_until.tzinfo is None:
                raise ValueError("snoozeUntil must include an explicit UTC offset")
            self.snooze_until = self.snooze_until.astimezone(timezone.utc)
        return self


class ReminderPatch(APIModel):
    fire_at: datetime | None = None
    status: Literal["scheduled", "cancelled"] | None = None

    @field_validator("fire_at")
    @classmethod
    def normalize_fire_at(cls, value):
        if value is not None:
            if value.tzinfo is None:
                raise ValueError("fireAt must include an explicit UTC offset")
            return value.astimezone(timezone.utc)
        return value

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be supplied")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status cannot be null")
        if "fire_at" in self.model_fields_set and self.fire_at is None:
            raise ValueError("fireAt cannot be null")
        return self
