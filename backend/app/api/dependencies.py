"""API dependencies."""

from fastapi import Depends
from app.database.session import get_db


# Re-export the database session dependency for convenience in routes.
get_db_session = get_db

__all__ = ["get_db_session"]
