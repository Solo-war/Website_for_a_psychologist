from __future__ import annotations

import json
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql+psycopg://schulte:schulte@db:5432/schulte"
    CORS_ORIGINS: list[str] = ["*"]

    DB_INIT_MAX_RETRIES: int = 15
    DB_INIT_RETRY_DELAY_SECONDS: float = 2.0

    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "admin123"
    ADMIN_DISPLAY_NAME: str = "Психолог (Администратор)"

    COOKIE_NAME: str = "schulte_session"
    COOKIE_SECURE: bool = False
    SESSION_TTL_HOURS: int = 720

    @field_validator("ADMIN_USERNAME", "ADMIN_PASSWORD", mode="after")
    @classmethod
    def validate_non_empty_admin_credential(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Admin credential environment variable must not be empty")
        return value

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return ["*"]
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return ["*"]


settings = Settings()
