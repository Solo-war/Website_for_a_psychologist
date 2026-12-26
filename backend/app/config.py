from __future__ import annotations

import json
from typing import Any

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

from app.security import normalize_username


class Settings(BaseSettings):
    """Класс: конфигурация приложения, загружаемая из переменных окружения и `.env`.

    Отвечает за хранение и валидацию параметров подключения к БД, CORS, повторных
    попыток инициализации БД, учётных данных администратора и настроек cookie-сессий.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = ""
    POSTGRES_USER: str = "schulte"
    POSTGRES_PASSWORD: str = "schulte"
    POSTGRES_DB: str = "schulte"
    CORS_ORIGINS: list[str] | str = ["*"]

    DB_INIT_MAX_RETRIES: int = Field(default=15, ge=1)
    DB_INIT_RETRY_DELAY_SECONDS: float = Field(default=2.0, ge=0)

    ADMIN_USERNAME: str = Field(default="admin", min_length=1, max_length=64)
    ADMIN_PASSWORD: str = Field(default="admin123", min_length=1, max_length=256)
    ADMIN_DISPLAY_NAME: str = Field(default="Психолог (Администратор)", max_length=255)

    COOKIE_NAME: str = "schulte_session"
    COOKIE_SECURE: bool = False
    SESSION_TTL_HOURS: int = Field(default=720, ge=1, le=2_147_483_647 // 3600)

    @model_validator(mode="after")
    def build_database_url(self):
        if not self.DATABASE_URL:
            self.DATABASE_URL = URL.create(
                "postgresql+psycopg",
                username=self.POSTGRES_USER,
                password=self.POSTGRES_PASSWORD,
                host="db",
                port=5432,
                database=self.POSTGRES_DB,
            ).render_as_string(hide_password=False)
        return self

    @field_validator("ADMIN_USERNAME", mode="before")
    @classmethod
    def normalize_admin_username(cls, value: Any) -> Any:
        return normalize_username(value) if isinstance(value, str) else value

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
