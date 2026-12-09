"""Typed application configuration loaded from the environment and ``.env``."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Security-sensitive settings supplied via environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    secret_key: SecretStr
    database_url: str = "sqlite:///./tickets.db"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=30, gt=0)
    cors_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]
    groq_api_key: SecretStr | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    ai_timeout_seconds: float = Field(default=12.0, gt=0)

    gemini_api_key: SecretStr | None = None
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dimensions: int = Field(default=768, gt=0)
    chroma_path: str = str(_BACKEND_DIR / "chroma_data")
    kb_collection_name: str = "resolved_tickets"
    kb_top_k: int = Field(default=3, ge=1, le=10)
    kb_autoindex: bool = True
    kb_embed_batch_size: int = Field(default=100, ge=1, le=100)

    @field_validator("chroma_path", mode="before")
    @classmethod
    def default_chroma_path(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return str(_BACKEND_DIR / "chroma_data")
        return value

    @field_validator("kb_collection_name", mode="before")
    @classmethod
    def default_kb_collection_name(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return "resolved_tickets"
        return value

    @field_validator("cors_origins")
    @classmethod
    def reject_wildcard_origins(cls, value: list[str]) -> list[str]:
        """Reject wildcard origins because credentials are always allowed."""
        if "*" in value:
            raise ValueError(
                "cors_origins may not contain '*' when credentials are enabled"
            )
        return value


settings = Settings()
