from datetime import date, datetime, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class APIModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class ScheduleCreate(APIModel):
    node_id: str | None = Field(default=None, min_length=36, max_length=36)
    schedule_kind: Literal["period", "time_block", "deadline", "availability"]
    planned_start_at: datetime | None = None
    planned_end_at: datetime | None = None
    planned_start_date: date | None = None
    planned_end_date: date | None = None
    deadline_at: datetime | None = None
    target_duration_seconds: int | None = Field(default=None, ge=0)
    timezone: str = "UTC"

    @model_validator(mode="after")
    def validate_schedule(self):
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError:
            raise ValueError("timezone must be a valid IANA timezone") from None
        for value in (self.planned_start_at, self.planned_end_at, self.deadline_at):
            if value is not None and value.tzinfo is None:
                raise ValueError("Datetime values must include an explicit UTC offset")

        has_date_boundaries = self.planned_start_date is not None or self.planned_end_date is not None
        has_instant_boundaries = self.planned_start_at is not None or self.planned_end_at is not None
        if has_date_boundaries and has_instant_boundaries:
            raise ValueError("Use either date-only boundaries or UTC instants, not both")
        if self.planned_start_at and self.planned_end_at and self.planned_end_at < self.planned_start_at:
            raise ValueError("plannedEndAt cannot precede plannedStartAt")
        if self.planned_start_date and self.planned_end_date and self.planned_end_date < self.planned_start_date:
            raise ValueError("plannedEndDate cannot precede plannedStartDate")

        if self.schedule_kind == "availability":
            if self.node_id is not None:
                raise ValueError("availability is user-level and must not reference nodeId")
            if self.deadline_at is not None or self.target_duration_seconds is not None:
                raise ValueError("availability cannot have a deadline or target duration")
            if has_date_boundaries:
                if self.planned_start_date is None or self.planned_end_date is None:
                    raise ValueError("availability requires both plannedStartDate and plannedEndDate")
                if self.planned_end_date < self.planned_start_date:
                    raise ValueError("availability end date cannot precede its start date")
            elif has_instant_boundaries:
                if self.planned_start_at is None or self.planned_end_at is None:
                    raise ValueError("availability requires both plannedStartAt and plannedEndAt")
                if self.planned_end_at <= self.planned_start_at:
                    raise ValueError("availability end must be after its start")
            else:
                raise ValueError("availability requires a bounded date-only or timed window")
        else:
            if self.node_id is None:
                raise ValueError("non-availability schedules require nodeId")
            if self.schedule_kind == "deadline":
                if self.deadline_at is None:
                    raise ValueError("deadline schedules require deadlineAt")
                if has_date_boundaries or has_instant_boundaries:
                    raise ValueError("deadline schedules cannot also have planned boundaries")
            elif self.deadline_at is not None:
                raise ValueError("Only deadline schedules may set deadlineAt")
            if self.schedule_kind == "time_block":
                if self.planned_start_at is None or self.planned_end_at is None:
                    raise ValueError("time_block schedules require plannedStartAt and plannedEndAt")
            if self.schedule_kind == "period" and not (has_date_boundaries or has_instant_boundaries):
                raise ValueError("period schedules require at least one planned boundary")

        for field in ("planned_start_at", "planned_end_at", "deadline_at"):
            value = getattr(self, field)
            if value is not None:
                setattr(self, field, value.astimezone(timezone.utc))
        return self


class SchedulePatch(APIModel):
    schedule_kind: Literal["period", "time_block", "deadline", "availability"] | None = None
    planned_start_at: datetime | None = None
    planned_end_at: datetime | None = None
    planned_start_date: date | None = None
    planned_end_date: date | None = None
    deadline_at: datetime | None = None
    target_duration_seconds: int | None = Field(default=None, ge=0)
    timezone: str | None = None
    status: Literal["active", "cancelled", "superseded"] | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self):
        for field in ("schedule_kind", "timezone", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self

