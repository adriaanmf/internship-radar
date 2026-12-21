from functools import cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "Internship Radar API"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    debug: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://radar:radar@localhost:5432/internship_radar"

    # Security & Auth
    jwt_secret_key: str = "change-me-to-a-secure-random-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    cors_origins: str = "http://localhost:5173"

    # AI Engine
    ai_provider: Literal["ollama", "gemini", "mock"] = "ollama"
    embedding_dim: int = 768
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "qwen2.5:7b"
    ollama_embed_model: str = "nomic-embed-text"
    gemini_api_key: str = ""
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_embed_model: str = "gemini-embedding-2"

    # Privacy, Rate Limiting & Ingestion
    enable_pii_scrubber: bool = True
    rate_limit_enabled: bool = True
    ingest_cron_token: str = "change-me-ingest-token"
    demo_user_enabled: bool = True

    # Email Verification (optional)
    email_verification_enabled: bool = False
    email_provider: Literal["smtp", "resend", "brevo", "console"] = "console"
    email_from: str = "Internship Radar <no-reply@internship-radar.dev>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    resend_api_key: str = ""
    brevo_api_key: str = ""
    verification_code_expire_minutes: int = 15

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@cache
def get_settings() -> Settings:
    return Settings()
