import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_string_list(values: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in values:
        normalized = item.strip()
        key = normalized.lower()
        if normalized and key not in seen:
            seen.add(key)
            cleaned.append(normalized)
    return cleaned


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    skills: list[str]
    target_roles: list[str]
    target_regions: list[str]
    work_authorizations: list[str]
    spoken_languages: list[str]
    preferred_modalities: list[str]
    experience_level: str
    sanitized_cv_text: str | None
    structured_cv: dict[str, Any] | None
    cv_version_hash: str | None
    embedding_provider: str | None
    updated_at: datetime


class ProfileUpdate(BaseModel):
    skills: list[str] | None = None
    target_roles: list[str] | None = None
    target_regions: list[str] | None = None
    work_authorizations: list[str] | None = None
    spoken_languages: list[str] | None = None
    preferred_modalities: list[str] | None = None
    experience_level: str | None = Field(default=None, min_length=2, max_length=40)

    @field_validator(
        "skills",
        "target_roles",
        "target_regions",
        "work_authorizations",
        "spoken_languages",
        "preferred_modalities",
    )
    @classmethod
    def validate_string_lists(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _clean_string_list(value)
