from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.services.ai.base import GapAnalysisOutput


class JobMatchSummaryRead(BaseModel):
    total_score: float
    skill_score: float
    semantic_score: float
    matched_skills: list[str] = Field(default_factory=list)
    missing_required: list[str] = Field(default_factory=list)
    missing_nice_to_have: list[str] = Field(default_factory=list)
    fit_warnings: list[str] = Field(default_factory=list)
    gap_analysis: GapAnalysisOutput | None = None
    computed_at: datetime | None = None


class AnalyzeJobRequest(BaseModel):
    language: Literal["en", "es"] = "en"
    force_refresh: bool = False


class RecomputeMatchesResponse(BaseModel):
    processed_jobs: int
    cv_version_hash: str
    embedding_provider: str
