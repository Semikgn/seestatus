"""Ortam degiskenlerinden okunan uygulama ayarlari."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """SEESTATUS_ onekli ortam degiskenleri. Ornekler icin .env.example."""

    model_config = SettingsConfigDict(
        env_prefix="SEESTATUS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "local"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://seestatus:seestatus@localhost:5432/seestatus"
    redis_url: str = "redis://localhost:6379/0"

    user_agent: str = "SeeStatus/1.0 (+https://seestatus.app/bot)"
    config_dir: Path = Path("config")

    mail_from: str = "no-reply@mail.seestatus.app"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    jwt_secret: str = Field(default="degistir-beni")
    jwt_ttl_minutes: int = 720

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
