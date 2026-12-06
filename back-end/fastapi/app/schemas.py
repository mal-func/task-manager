from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator

class RegisterRequest(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    @field_validator("name")
    @classmethod
    def trim_name(cls, value):
        value = value.strip()
        if not value: raise ValueError("Name is required.")
        return value
    @field_validator("email")
    @classmethod
    def normalize_email(cls, value): return value.strip().lower()

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    @field_validator("email")
    @classmethod
    def normalize_email(cls, value): return value.strip().lower()

class SetUserRolesRequest(BaseModel):
    roles: list[str] = Field(min_length=1, max_length=50)
    @field_validator("roles")
    @classmethod
    def normalize_roles(cls, values):
        cleaned = [v.strip() for v in values]
        if any(not v for v in cleaned): raise ValueError("Role names can't be empty.")
        return list(dict.fromkeys(cleaned))

class MemoryNodeCreate(BaseModel):
    type: str = Field(default="thing", min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=240)
    description: str | None = None
    properties: dict = Field(default_factory=dict)
    status: str | None = Field(default=None, max_length=30)
    @field_validator("type", "title")
    @classmethod
    def trim_required(cls, value):
        value = value.strip()
        if not value: raise ValueError("This field cannot be empty.")
        return value

class MemoryNodeUpdate(BaseModel):
    type: str | None = Field(default=None, min_length=1, max_length=40)
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = None
    properties: dict | None = None
    status: str | None = Field(default=None, max_length=30)
    @field_validator("type", "title")
    @classmethod
    def trim_optional(cls, value):
        if value is None: return value
        value = value.strip()
        if not value: raise ValueError("This field cannot be empty.")
        return value

class MemoryRelationshipCreate(BaseModel):
    source_id: str = Field(min_length=36, max_length=36)
    target_id: str = Field(min_length=36, max_length=36)
    type: str = Field(default="related to", min_length=1, max_length=60)
    properties: dict = Field(default_factory=dict)
    @field_validator("type")
    @classmethod
    def trim_type(cls, value):
        value = value.strip()
        if not value: raise ValueError("Relationship type cannot be empty.")
        return value

class TimerStartRequest(BaseModel):
    node_id: str | None = Field(default=None, min_length=36, max_length=36)

class MemorySessionCreate(BaseModel):
    node_id: str | None = Field(default=None, min_length=36, max_length=36)
    title: str = Field(min_length=1, max_length=240)
    started_at: datetime
    context_before: str | None = None
    @field_validator("title")
    @classmethod
    def trim_session_title(cls, value):
        value = value.strip()
        if not value: raise ValueError("Session title cannot be empty.")
        return value

class MemorySessionUpdate(BaseModel):
    context_before: str | None = None
    ended_at: datetime | None = None
    notes: str | None = None
    next_step: str | None = None
