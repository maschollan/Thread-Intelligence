"""Application core configuration."""

import os
from pydantic import field_validator
from pydantic_settings import BaseSettings
from typing import List


# Resolve project root (parent of backend/) so paths work regardless of cwd.
_HERE = os.path.dirname(os.path.abspath(__file__))          # .../backend/app/core
_APP_DIR = os.path.dirname(_HERE)                            # .../backend/app
_BACKEND_DIR = os.path.dirname(_APP_DIR)                     # .../backend
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)                # .../threadsku
_DEFAULT_DB_PATH = os.path.join(_PROJECT_ROOT, "data", "database", "threads.db")

# Public path constants for scripts and startup checks.
PROJECT_ROOT = _PROJECT_ROOT
BACKEND_DIR = _BACKEND_DIR


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    APP_NAME: str = "Threads Local Social Listening & Trend Intelligence"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Database (SQLite, synchronous SQLAlchemy 2)
    DATABASE_URL: str = f"sqlite:///{_DEFAULT_DB_PATH}"
    VERIFY_DATABASE_SCHEMA: bool = True

    # Security
    SECRET_KEY: str = "change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Threads OAuth configuration
    THREADS_APP_ID: str = ""
    THREADS_APP_SECRET: str = ""
    THREADS_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/threads/callback"
    THREADS_AUTH_BASE_URL: str = "https://threads.com/oauth/authorize"
    THREADS_OAUTH_ENCRYPTION_KEY: str = ""
    THREADS_OAUTH_STATE_TTL_SECONDS: int = 600
    THREADS_TOKEN_REFRESH_DAYS: int = 7

    # Frontend redirect target after the OAuth callback completes.
    FRONTEND_URL: str = "http://localhost:5173"

    @field_validator("DATABASE_URL")
    @classmethod
    def resolve_sqlite_url(cls, value: str) -> str:
        """Resolve relative SQLite paths against the project root.

        Alembic and the app may run from different working directories. Keeping
        a single resolved path prevents them from silently using different
        database files.
        """
        prefix = "sqlite:///"
        if not value.startswith(prefix):
            return value

        raw_path = value[len(prefix):]
        if not raw_path or raw_path.startswith(":memory:"):
            return value

        if not os.path.isabs(raw_path):
            raw_path = os.path.join(_PROJECT_ROOT, raw_path)

        normalized = os.path.abspath(raw_path).replace("\\", "/")
        return f"sqlite:///{normalized}"

    class Config:
        env_file = os.path.join(_BACKEND_DIR, ".env")
        env_file_encoding = "utf-8"


settings = Settings()
