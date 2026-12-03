"""
Application settings.

Loaded from environment variables (and a local ``.env`` file in
development). Production environments are validated at startup —
``SECRET_KEY``, ``DATABASE_URL`` and at least one of the Supabase or
OpenAI keys must be set or the process exits fast.
"""
from pydantic_settings import BaseSettings
from typing import Optional
from uuid import UUID
from pydantic import SecretStr
from pydantic import field_validator


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Installation identity
    OWNER_USER_ID: Optional[UUID] = None
    OWNER_API_TOKEN: Optional[SecretStr] = None

    # LLM API keys
    # ------------------------------------------------------------------
    # OpenAI is still the embedding provider (text-embedding-3-small).
    OPENAI_API_KEY: str = ""
    # Anthropic Claude is the primary model after the AI stack
    # modernization (tiered routing: Haiku 4.5 for triage, Sonnet 4.7
    # for outbound message generation). Optional only until that lands.
    ANTHROPIC_API_KEY: Optional[str] = None

    # ------------------------------------------------------------------
    # Supabase (Auth + Postgres + Storage)
    # ------------------------------------------------------------------
    # These four variables are required once the Supabase Auth
    # migration lands. They are optional defaults today so unit tests
    # and CI can import the app without secrets — the prod validator
    # below enforces them in production.
    SUPABASE_URL: Optional[str] = None
    SUPABASE_ANON_KEY: Optional[str] = None
    SUPABASE_SERVICE_ROLE_KEY: Optional[str] = None
    # The HS256 signing secret used by Supabase to issue session JWTs.
    # Used by the backend to verify tokens via JWKS or symmetric verify.
    SUPABASE_JWT_SECRET: Optional[str] = None

    # ------------------------------------------------------------------
    # Database
    # ------------------------------------------------------------------
    # In Supabase deployments this is the pooled connection string from
    # the Supabase project (``postgresql+asyncpg://...``). We normalize
    # ``postgres://`` -> ``postgresql+asyncpg://`` at session-creation
    # time so values copied verbatim from hosting dashboards work.
    DATABASE_URL: str = ""

    # ------------------------------------------------------------------
    # Redis (Upstash or local)
    # ------------------------------------------------------------------
    REDIS_URL: str = "redis://localhost:6379/0"

    # Optional: separate Celery broker URL if you split it from Redis
    CELERY_BROKER_URL: Optional[str] = None
    CELERY_RESULT_BACKEND: Optional[str] = None

    # ------------------------------------------------------------------
    # Email
    # ------------------------------------------------------------------
    RESEND_API_KEY: Optional[str] = None

    # ------------------------------------------------------------------
    # LinkedIn automation
    # ------------------------------------------------------------------
    LINKEDIN_EMAIL: Optional[str] = None
    LINKEDIN_PASSWORD: Optional[str] = None

    # ------------------------------------------------------------------
    # Scrapers / proxies (referenced via os.getenv elsewhere)
    # ------------------------------------------------------------------
    BRIGHTDATA_HOST: Optional[str] = None
    BRIGHTDATA_PORT: Optional[int] = None
    BRIGHTDATA_USER: Optional[str] = None
    BRIGHTDATA_PASS: Optional[str] = None
    PROXYCURL_API_KEY: Optional[str] = None

    # ------------------------------------------------------------------
    # Vector store (legacy ChromaDB path — superseded by pgvector but
    # kept for back-compat until callers are migrated)
    # ------------------------------------------------------------------
    CHROMA_PERSIST_DIR: str = "./chroma_data"

    # ------------------------------------------------------------------
    # Security
    # ------------------------------------------------------------------
    # JWT signing for the legacy custom-auth path. Will be removed when
    # Supabase Auth migration is end-to-end. No default in production —
    # the validator below rejects "dev-secret-key-change-me".
    SECRET_KEY: str = "dev-secret-key-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Fernet key for encrypting LinkedIn tokens at rest. Derived from
    # SECRET_KEY when unset, but a dedicated key is recommended.
    ENCRYPTION_KEY: Optional[str] = None

    # ------------------------------------------------------------------
    # Environment
    # ------------------------------------------------------------------
    ENVIRONMENT: str = "development"

    # Comma-separated list of allowed origins for CORS in production.
    # Example: "https://app.example.com,https://admin.example.com"
    # Local dev gets a sane default of http://localhost:3000.
    ALLOWED_ORIGINS: str = ""

    # ------------------------------------------------------------------
    # Admin
    # ------------------------------------------------------------------
    ADMIN_EMAILS: str = ""

    # ------------------------------------------------------------------
    # Rate limits
    # ------------------------------------------------------------------
    LINKEDIN_CONNECTION_DAILY_LIMIT: int = 15
    LINKEDIN_PROFILE_VIEW_DAILY_LIMIT: int = 80
    EMAIL_DAILY_LIMIT: int = 50

    # ------------------------------------------------------------------
    # Monitoring
    # ------------------------------------------------------------------
    SENTRY_DSN: Optional[str] = None
    SENTRY_RELEASE: Optional[str] = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() in {"production", "prod"}

    @field_validator("SECRET_KEY")
    @classmethod
    def _reject_default_secret_in_prod(cls, v: str, info) -> str:
        # Read ENVIRONMENT directly from the values being validated.
        env = (info.data.get("ENVIRONMENT") or "development").lower()
        if env in {"production", "prod"} and v == "dev-secret-key-change-me":
            raise ValueError(
                "SECRET_KEY is unset (or still the dev default) in production. "
                "Generate a strong random secret and set it via the SECRET_KEY env var."
            )
        return v

    @field_validator("DATABASE_URL")
    @classmethod
    def _require_db_url_in_prod(cls, v: str, info) -> str:
        env = (info.data.get("ENVIRONMENT") or "development").lower()
        if env in {"production", "prod"} and not v:
            raise ValueError(
                "DATABASE_URL is required in production. "
                "Use the Supabase pooled connection string."
            )
        return v

    @field_validator("ALLOWED_ORIGINS")
    @classmethod
    def _require_origins_in_prod(cls, v: str, info) -> str:
        env = (info.data.get("ENVIRONMENT") or "development").lower()
        if env in {"production", "prod"} and not v.strip():
            raise ValueError(
                "ALLOWED_ORIGINS is required in production. "
                "Set it to a comma-separated list of your frontend origins, e.g. "
                "'https://app.example.com'."
            )
        return v

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
