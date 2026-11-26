"""Security utilities (placeholder for OAuth/token handling in later phases)."""

from app.core.config import settings


SECRET_KEY = settings.SECRET_KEY
ALGORITHM = settings.ALGORITHM

__all__ = ["SECRET_KEY", "ALGORITHM"]
