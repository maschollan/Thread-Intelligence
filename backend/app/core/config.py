"""Application core configuration."""

import os
from pydantic_settings import BaseSettings
from typing import List


# Resolve project root (parent of backend/) so paths work regardless of cwd.
_HERE = os.path.dirname(os.path.abspath(__file__))          # .../backend/app/core
_APP_DIR = os.path.dirname(_HERE)                            # .../backend/app
_BACKEND_DIR = os.path.dirname(_APP_DIR)                     # .../backend
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)                # .../threadsku
_DEFAULT_DB_PATH = os.path.join(_PROJECT_ROOT, "data", "database", "threads.db")


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    APP_NAME: str = "Threads Local Social Listening & Trend Intelligence"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Database (SQLite, synchronous SQLAlchemy 2)
    DATABASE_URL: str = f"sqlite:///{_DEFAULT_DB_PATH}"

    # Security
    SECRET_KEY: str = "change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Threads OAuth configuration
    THREADS_APP_ID: str = ""
    THREADS_APP_SECRET: str = ""
    THREADS_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/threads/callback"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
