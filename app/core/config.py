from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import (
    BaseSettings,
    NoDecode,
    SettingsConfigDict,
)


class Settings(BaseSettings):
    app_name: str = "EvalForge"

    app_env: str = "development"
    debug: bool = True

    api_v1_prefix: str = "/api/v1"

    database_url: str = (
        "postgresql+psycopg://evalforge:"
        "evalforge_dev@localhost:5432/evalforge"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    service_name: str = "evalforge-api"

    otel_enabled: bool = False
    otel_exporter_endpoint: str | None = None

    prometheus_enabled: bool = True

    log_level: str = "INFO"

    redis_url: str = "redis://localhost:6379/0"

    # Service name reported by Celery workers' traces.
    worker_service_name: str = "evalforge-worker"

    # Must exceed the longest experiment; see celery_app.py.
    celery_visibility_timeout_seconds: int = 6 * 60 * 60

    # Browser origins allowed to call the API. Set as a
    # comma-separated list, e.g.
    # CORS_ORIGINS=http://localhost:3000,https://evalforge.example.com
    # An origin is scheme + host + port, with no trailing slash.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_cors_origins(cls, value):
        if isinstance(value, str):
            return [
                origin.strip().rstrip("/")
                for origin in value.split(",")
                if origin.strip()
            ]

        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()