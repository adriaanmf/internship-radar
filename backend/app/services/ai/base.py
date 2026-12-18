import math
from typing import Any, Protocol

from pydantic import BaseModel, Field

TARGET_EMBEDDING_DIM = 768


class JobRequirementsExtraction(BaseModel):
    required_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)


class GapAnalysisOutput(BaseModel):
    language: str = "en"
    strengths: list[str] = Field(default_factory=list)
    critical_gaps: list[str] = Field(default_factory=list)
    nice_to_have_gaps: list[str] = Field(default_factory=list)
    action_plan: list[str] = Field(default_factory=list)
    summary: str = ""


def normalize_embedding_768(values: list[float], dim: int = TARGET_EMBEDDING_DIM) -> list[float]:
    """Ensure a vector has exact target dimensionality and unit L2 norm."""
    if len(values) < dim:
        padded = list(values) + [0.0] * (dim - len(values))
    else:
        padded = list(values[:dim])

    norm = math.sqrt(sum(v * v for v in padded))
    if norm == 0.0:
        return [0.0] * dim
    return [v / norm for v in padded]


class AIProvider(Protocol):
    provider_name: str

    async def embed_text(self, text: str) -> list[float]:
        """Generate a normalized 768-dimensional embedding vector for text."""
        ...

    async def extract_job_requirements(
        self, title: str, description: str
    ) -> JobRequirementsExtraction:
        """Extract structured required and nice-to-have skills from a job posting."""
        ...

    async def generate_gap_analysis(
        self,
        *,
        job_title: str,
        company: str,
        fit_context: dict[str, Any],
        language: str = "en",
    ) -> GapAnalysisOutput:
        """Generate an actionable, structured gap analysis from an anonymized diff."""
        ...
