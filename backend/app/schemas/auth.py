"""Pydantic models for the ``/api/auth`` endpoints (see ``.claude/AUTH_CONTRACT.md``)."""

from datetime import UTC, datetime

from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)
    display_name: str | None = Field(default=None, max_length=1024)


class LoginRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


class UserOut(BaseModel):
    """The signed-in user. ``created_at`` is UTC (serialised with a trailing ``Z``)."""

    id: int
    email: str
    display_name: str | None = None
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def _as_utc(cls, value: datetime) -> datetime:
        # The database stores naive UTC; without a zone the browser would read it as local time.
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value
