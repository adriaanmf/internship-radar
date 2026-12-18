import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ApplicationStatus = Literal[
    "saved",
    "preparing",
    "applied",
    "interview",
    "offer",
    "rejected",
]


class ApplicationJobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    company: str
    location: str
    region: str
    modality: str
    seniority: str
    url: str | None


class ApplicationEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_id: uuid.UUID
    event_type: str
    old_status: str | None
    new_status: str | None
    note: str | None
    created_at: datetime


class ApplicationCreate(BaseModel):
    job_id: uuid.UUID
    status: ApplicationStatus = "saved"
    priority: int = Field(default=2, ge=1, le=3)
    deadline_at: datetime | None = None
    notes: str | None = None
    next_action_at: datetime | None = None


class ApplicationUpdate(BaseModel):
    status: ApplicationStatus | None = None
    priority: int | None = Field(default=None, ge=1, le=3)
    applied_at: datetime | None = None
    deadline_at: datetime | None = None
    cv_version_used: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    next_action_at: datetime | None = None
    event_note: str | None = None


class ApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    job_id: uuid.UUID
    status: str
    priority: int
    applied_at: datetime | None
    deadline_at: datetime | None
    cv_version_used: str | None
    notes: str | None
    next_action_at: datetime | None
    created_at: datetime
    updated_at: datetime
    job: ApplicationJobSummary
    events: list[ApplicationEventRead]
