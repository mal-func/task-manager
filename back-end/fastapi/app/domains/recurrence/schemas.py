from datetime import date, datetime, time, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class APIModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class RecurrenceRuleCreate(APIModel):
    node_id: str = Field(min_length=36, max_length=36)
    frequency: Literal["daily", "weekly", "monthly", "custom"]
    interval: int = Field(default=1, ge=1, le=365)
    by_weekday: list[int] | None = None
    local_time: time | None = None
    timezone: str
    start_date: date
    end_date: date | None = None
    max_occurrences: int | None = Field(default=None, ge=1)
    duration_seconds: int | None = Field(default=None, ge=0)
    reminder_offset_seconds: int | None = Field(default=None, ge=0)

    @field_validator("local_time")
    @classmethod
    def reject_timezone_in_time(cls, value):
        if value is not None and value.tzinfo is not None:
            raise ValueError("localTime must be a wall-clock time without a timezone")
        if value is not None and value.microsecond:
            raise ValueError("localTime precision is limited to whole seconds")
        return value

    @model_validator(mode="after")
    def validate_rule(self):
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError:
            raise ValueError("timezone must be a valid IANA timezone") from None
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("endDate cannot precede startDate")
        if self.by_weekday is not None:
            if not self.by_weekday or any(day < 0 or day > 6 for day in self.by_weekday):
                raise ValueError("byWeekday must contain weekday numbers from 0 (Monday) to 6 (Sunday)")
            if len(set(self.by_weekday)) != len(self.by_weekday):
                raise ValueError("byWeekday cannot contain duplicates")
        if self.frequency == "custom" and not self.by_weekday:
            raise ValueError("custom recurrence requires byWeekday")
        return self


class RecurrenceRulePatch(APIModel):
    frequency: Literal["daily", "weekly", "monthly", "custom"] | None = None
    interval: int | None = Field(default=None, ge=1, le=365)
    by_weekday: list[int] | None = None
    local_time: time | None = None
    timezone: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    max_occurrences: int | None = Field(default=None, ge=1)
    duration_seconds: int | None = Field(default=None, ge=0)
    reminder_offset_seconds: int | None = Field(default=None, ge=0)
    status: Literal["active", "paused", "ended"] | None = None

    @field_validator("local_time")
    @classmethod
    def reject_timezone_in_patch_time(cls, value):
        if value is not None and value.tzinfo is not None:
            raise ValueError("localTime must be a wall-clock time without a timezone")
        if value is not None and value.microsecond:
            raise ValueError("localTime precision is limited to whole seconds")
        return value

    @model_validator(mode="after")
    def reject_null_status(self):
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status cannot be null")
        return self


class OccurrencePatch(APIModel):
    status: Literal["in_progress", "completed", "skipped", "dismissed"] | None = None
    scheduled_date: date | None = None
    scheduled_start_at: datetime | None = None
    scheduled_end_at: datetime | None = None
    deadline_at: datetime | None = None

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("At least one occurrence field must be supplied")
        reschedule_fields = {"scheduled_date", "scheduled_start_at", "scheduled_end_at", "deadline_at"}
        if self.status is None and not reschedule_fields.intersection(self.model_fields_set):
            raise ValueError("A non-null status or rescheduling field is required")
        if self.status is not None and reschedule_fields.intersection(self.model_fields_set):
            raise ValueError("Change occurrence status or reschedule it in one request, not both")
        for value in (self.scheduled_start_at, self.scheduled_end_at, self.deadline_at):
            if value is not None and value.tzinfo is None:
                raise ValueError("Occurrence datetimes must include an explicit UTC offset")
        if self.scheduled_start_at and self.scheduled_end_at and self.scheduled_end_at < self.scheduled_start_at:
            raise ValueError("scheduledEndAt cannot precede scheduledStartAt")
        for field in ("scheduled_start_at", "scheduled_end_at", "deadline_at"):
            value = getattr(self, field)
            if value is not None:
                setattr(self, field, value.astimezone(timezone.utc))
        return self
