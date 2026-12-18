import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.match import JobMatchSummaryRead

RegionType = Literal["EU", "NA", "REMOTE", "OTHER"]
ModalityType = Literal["remote", "hybrid", "onsite"]
SeniorityType = Literal["intern", "new_grad", "junior", "coop"]


class JobOfferCreate(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    company: str = Field(min_length=1, max_length=255)
    location: str = Field(default="", max_length=255)
    region: RegionType = "EU"
    country_code: str | None = Field(default=None, min_length=2, max_length=8)
    modality: ModalityType = "onsite"
    seniority: SeniorityType = "intern"
    url: str | None = Field(default=None, max_length=1024)
    source: str = Field(default="manual", min_length=2, max_length=64)
    external_id: str | None = Field(default=None, max_length=255)
    languages_required: list[str] = Field(default_factory=list)
    requires_local_work_auth: bool = False
    description_raw: str = Field(default="")
    deadline_at: datetime | None = None
    published_at: datetime | None = None


class JobOfferUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    company: str | None = Field(default=None, min_length=1, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    region: RegionType | None = None
    country_code: str | None = Field(default=None, min_length=2, max_length=8)
    modality: ModalityType | None = None
    seniority: SeniorityType | None = None
    url: str | None = Field(default=None, max_length=1024)
    languages_required: list[str] | None = None
    requires_local_work_auth: bool | None = None
    description_raw: str | None = None
    deadline_at: datetime | None = None
    is_active: bool | None = None


class JobOfferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_by_user_id: uuid.UUID | None
    source: str
    external_id: str | None
    dedup_hash: str
    url: str | None
    title: str
    company: str
    location: str
    region: str
    country_code: str | None
    modality: str
    seniority: str
    languages_required: list[str]
    requires_local_work_auth: bool
    description_raw: str
    parsed_requirements: dict[str, Any] | None
    deadline_at: datetime | None
    published_at: datetime | None
    is_active: bool
    created_at: datetime
    match: JobMatchSummaryRead | None = None


class JobListResponse(BaseModel):
    items: list[JobOfferRead]
    total: int
    page: int
    page_size: int


class JobImportRequest(BaseModel):
    url: str | None = Field(default=None, max_length=1024)
    raw_text: str | None = None
    title: str | None = Field(default=None, min_length=2, max_length=255)
    company: str | None = Field(default=None, min_length=1, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    deadline_at: datetime | None = None
