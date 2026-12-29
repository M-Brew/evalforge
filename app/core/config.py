from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import (
    BaseSettings,
    NoDecode,
    SettingsConfigDict,
)


# Used only outside production so the API starts without
# configuration. Rejected when APP_ENV is production.
DEVELOPMENT_JWT_SECRET = "development-only-insecure-jwt-secret-change-me"

MIN_JWT_SECRET_LENGTH = 32

# Values that must never be used as the production secret: the
# development default and the .env.example placeholder.
PLACEHOLDER_JWT_SECRETS = frozenset({
    DEVELOPMENT_JWT_SECRET,
    "replace-with-a-long-random-secret",
})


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

    # --- Authentication -------------------------------------------

    jwt_secret_key: str = DEVELOPMENT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # Browsers receive the access token in an HTTP-only cookie,
    # so page scripts cannot read it. API clients may instead
    # send it as "Authorization: Bearer <token>".
    auth_cookie_name: str = "evalforge_access_token"
    # Must be true when the API is served over HTTPS.
    auth_cookie_secure: bool = False
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Set to false to stop new accounts being created through
    # the API (users can still be created with the CLI).
    registration_enabled: bool = True

    # --- Judge model ----------------------------------------------

    # The LiteLLM model that the judge-based evaluators
    # (llm_judge, faithfulness, context_precision, context_recall)
    # call, e.g. "openai/gpt-4o-mini". Unset, those evaluators are
    # not registered and fail if an experiment uses them.
    judge_model: str | None = None

    # Optional: by default LiteLLM uses the provider's usual key
    # variable, such as OPENAI_API_KEY.
    judge_api_key: str | None = None

    # --- Endpoint targets -----------------------------------------
    #
    # Experiments can call an application's HTTP endpoint. Workers
    # make those requests, so these settings limit where they may
    # go; see app/adapters/url_safety.py.

    # Allow endpoints on private, loopback and link-local
    # addresses. Unset, this is true outside production (so a
    # service on localhost works) and false in production.
    target_allow_private_networks: bool | None = None

    # If set, the only hosts endpoints may use, comma-separated;
    # "*.example.com" allows its subdomains. Hosts listed may be
    # on private addresses.
    target_allowed_hosts: Annotated[list[str], NoDecode] = []

    # Largest endpoint response read, in bytes.
    target_max_response_bytes: int = 5 * 1024 * 1024

    # --- Request and execution limits -----------------------------

    # Provider request timeout, used when an experiment does not
    # set one, and the most an experiment may set.
    model_timeout_seconds: float = 60.0
    model_max_timeout_seconds: float = 300.0

    # Attempts per model call for transient provider errors
    # (timeouts, rate limits, 5xx), with exponential backoff.
    model_max_retries: int = 3
    model_retry_backoff_seconds: float = 1.0
    model_retry_backoff_max_seconds: float = 30.0

    # Output token limit, used when an experiment does not set
    # max_tokens, and the most an experiment may set.
    model_default_max_output_tokens: int = 2048
    model_max_output_tokens: int = 8192

    # Largest rendered prompt, in characters.
    max_prompt_characters: int = 100_000

    # Queued or running experiments allowed per project.
    max_active_experiments_per_project: int = 3

    # --- Background execution -------------------------------------

    # How long a worker holds an example before another worker
    # may take it over. Must exceed the longest model call plus
    # evaluation, including retries.
    example_lease_seconds: int = 15 * 60

    # Times an example may be started before it is failed. An
    # example is only started again after a worker died holding
    # it, so this bounds repeated (and possibly billed) model
    # calls for an example that crashes its worker.
    max_example_attempts: int = 3

    # Outbox dispatcher.
    outbox_poll_interval_seconds: float = 1.0
    outbox_batch_size: int = 50
    outbox_max_attempts: int = 10
    outbox_retry_backoff_max_seconds: int = 300

    @field_validator(
        "judge_model",
        "judge_api_key",
        "target_allow_private_networks",
        mode="before",
    )
    @classmethod
    def empty_means_unset(cls, value):
        # .env.example leaves optional values empty (JUDGE_MODEL=):
        # that means unset, not an empty string.
        if isinstance(value, str) and not value.strip():
            return None

        return value

    @field_validator("target_allowed_hosts", mode="before")
    @classmethod
    def split_allowed_hosts(cls, value):
        if isinstance(value, str):
            return [
                host.strip().lower()
                for host in value.split(",")
                if host.strip()
            ]

        return value

    @model_validator(mode="after")
    def default_private_network_policy(self) -> "Settings":
        if self.target_allow_private_networks is None:
            self.target_allow_private_networks = not self.is_production

        return self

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

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @model_validator(mode="after")
    def check_production_settings(self) -> "Settings":
        if not self.is_production:
            return self

        if (
            self.jwt_secret_key in PLACEHOLDER_JWT_SECRETS
            or len(self.jwt_secret_key) < MIN_JWT_SECRET_LENGTH
        ):
            raise ValueError(
                "JWT_SECRET_KEY must be set to a random value of at "
                f"least {MIN_JWT_SECRET_LENGTH} characters in "
                "production."
            )

        if self.debug:
            # Debug mode returns tracebacks to clients.
            raise ValueError("DEBUG must be false in production.")

        if not self.auth_cookie_secure:
            raise ValueError(
                "AUTH_COOKIE_SECURE must be true in production."
            )

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
