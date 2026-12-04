"""Relationships package."""

from app.services.relationships.relationship_service import (  # noqa: F401
    RelationshipService,
    STRONG_THRESHOLD,
    MODERATE_THRESHOLD,
    WEAK_THRESHOLD,
)

__all__ = [
    "RelationshipService",
    "STRONG_THRESHOLD",
    "MODERATE_THRESHOLD",
    "WEAK_THRESHOLD",
]
