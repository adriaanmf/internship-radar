import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    skills: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    target_roles: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    target_regions: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    work_authorizations: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    spoken_languages: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    preferred_modalities: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    experience_level: Mapped[str] = mapped_column(String(40), default="intern", nullable=False)
    sanitized_cv_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    structured_cv: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    cv_version_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    embedding_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cv_embedding: Mapped[list[float] | None] = mapped_column(Vector(768), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="profile")
