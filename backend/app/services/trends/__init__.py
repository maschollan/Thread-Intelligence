"""Trends package."""

from app.services.trends.trend_service import (  # noqa: F401
    TrendService,
    TIME_WINDOWS,
    TREND_THRESHOLDS,
    TREND_EMERGING,
    TREND_RISING,
    TREND_STABLE,
    TREND_DECLINING,
)

__all__ = [
    "TrendService",
    "TIME_WINDOWS",
    "TREND_THRESHOLDS",
    "TREND_EMERGING",
    "TREND_RISING",
    "TREND_STABLE",
    "TREND_DECLINING",
]
