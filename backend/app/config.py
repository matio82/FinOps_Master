"""Application configuration - loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    APP_NAME: str = "FinOps"
    APP_ENV: str = "development"
    SECRET_KEY: str = "change-me-in-production"
    DEBUG: bool = False

    # Database (defaults to asyncpg Postgres; supports sqlite+aiosqlite for local dev/tests)
    DATABASE_URL: str = "postgresql+asyncpg://hesabdar:hesabdar_dev@localhost:5432/hesabdar"
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"

    # AI / LLM (Provider-based: Gemini, OpenAI, Claude)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.1-flash-lite-preview"
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = ""
    LLM_MODEL: str = "gpt-4o-mini"
    CLAUDE_API_KEY: str = ""
    CLAUDE_MODEL: str = "claude-sonnet-4-20250514"
    WHISPER_MODEL: str = "whisper-1"
    AI_PROVIDER_ORDER: str = "gemini,openai,claude"
    AI_LOGIC_VERSION: str = "v1.1-evidence-first"

    # OCR
    OCR_ENGINE: str = "auto"

    # Telegram (Finance Account Webhook)
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_WEBHOOK_SECRET: str = ""
    TELEGRAM_WEBHOOK_URL: str = ""

    # File storage
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 20

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:5173"]

    # Matching thresholds & default controls
    AUTO_CONFIRM_THRESHOLD: float = 85.0
    REVIEW_THRESHOLD: float = 60.0
    DEFAULT_EXPENSE_APPROVAL_LIMIT_IRR: float = 500_000_000.0
    MISSING_PAYMENT_ALERT_DAYS: int = 3

    @property
    def cors_origins_list(self) -> List[str]:
        return self.CORS_ORIGINS


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
