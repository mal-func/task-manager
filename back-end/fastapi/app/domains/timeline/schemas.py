"""Timeline response contracts."""
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class TimelineRange(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_at: datetime
    to_at: datetime
    as_of: datetime
    timezone: str = "UTC"


class TimelineInterval(BaseModel):
    id: str
    kind: str
    start: datetime
    end: datetime | None
    mode: str | None = None
    node_id: str | None = None
    session_id: str | None = None
    title: str | None = None
    is_open: bool = False


class TimelineEvent(BaseModel):
    id: str
    event_type: str
    entity_type: str
    entity_id: str
    occurred_at: datetime
    metadata: dict = {}

