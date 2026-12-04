"""Trend routes (national, regional, emerging, timeline, snapshots)."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.services.trends.trend_service import (
    TrendService,
    TIME_WINDOWS,
    TREND_THRESHOLDS,
    TREND_EMERGING,
    TREND_RISING,
    TREND_STABLE,
    TREND_DECLINING,
)
from app.models.region import Region

router = APIRouter(prefix="/trends", tags=["Trends"])


@router.get("/national")
def get_national_trends(
    db: Session = Depends(get_db_session),
    window: str = Query("24h", description="Time window: 1h, 6h, 24h, 7d, 30d"),
    limit: int = Query(20, ge=1, le=100),
):
    """Get national trending keywords.

    Analyzes all collected records without a regional filter.
    Results represent the collected Threads dataset, not the entire population.
    """
    if window not in TIME_WINDOWS:
        return {
            "error": f"Invalid window '{window}'. Supported: {list(TIME_WINDOWS.keys())}",
            "supported_windows": list(TIME_WINDOWS.keys()),
        }

    service = TrendService(db)
    try:
        result = service.get_national_trends(window=window, limit=limit)
        return result
    finally:
        service.close()


@router.get("/regional")
def get_regional_trends(
    db: Session = Depends(get_db_session),
    region_id: int = Query(..., description="Region ID"),
    window: str = Query("24h", description="Time window: 1h, 6h, 24h, 7d, 30d"),
    limit: int = Query(20, ge=1, le=100),
):
    """Get regional trending keywords for a specific region.

    Results are clearly scoped to the selected region — never mixed with national.
    """
    if window not in TIME_WINDOWS:
        return {
            "error": f"Invalid window '{window}'. Supported: {list(TIME_WINDOWS.keys())}",
            "supported_windows": list(TIME_WINDOWS.keys()),
        }

    service = TrendService(db)
    try:
        result = service.get_regional_trends(
            region_id=region_id, window=window, limit=limit
        )
        return result
    finally:
        service.close()


@router.get("/regions")
def list_regions(
    db: Session = Depends(get_db_session),
):
    """List all configured regions for regional trend selection."""
    regions = db.query(Region).order_by(Region.name).all()
    return {
        "total": len(regions),
        "regions": [
            {
                "id": r.id,
                "name": r.name,
                "region_type": r.region_type,
                "parent_region_id": r.parent_region_id,
            }
            for r in regions
        ],
    }


@router.get("/emerging")
def get_emerging_trends(
    db: Session = Depends(get_db_session),
    window: str = Query("24h", description="Time window: 1h, 6h, 24h, 7d, 30d"),
    limit: int = Query(10, ge=1, le=50),
):
    """Get emerging trends (high growth from zero or low baseline)."""
    if window not in TIME_WINDOWS:
        return {
            "error": f"Invalid window '{window}'. Supported: {list(TIME_WINDOWS.keys())}",
            "supported_windows": list(TIME_WINDOWS.keys()),
        }

    service = TrendService(db)
    try:
        result = service.get_emerging_trends(window=window, limit=limit)
        return result
    finally:
        service.close()


@router.get("/timeline")
def get_trend_timeline(
    db: Session = Depends(get_db_session),
    keyword_id: int = Query(..., description="Keyword ID"),
    window: str = Query("24h", description="Time window: 1h, 6h, 24h, 7d, 30d"),
    num_periods: int = Query(7, ge=1, le=30, description="Number of historical periods"),
    region_id: Optional[int] = Query(None, description="Optional region filter"),
):
    """Get historical timeline for a keyword across multiple time periods.

    Uses consistent windows for historical comparison.
    """
    if window not in TIME_WINDOWS:
        return {
            "error": f"Invalid window '{window}'. Supported: {list(TIME_WINDOWS.keys())}",
            "supported_windows": list(TIME_WINDOWS.keys()),
        }

    service = TrendService(db)
    try:
        result = service.get_historical_timeline(
            keyword_id=keyword_id,
            window=window,
            num_periods=num_periods,
            region_id=region_id,
        )
        return result
    finally:
        service.close()


@router.get("/snapshots")
def get_trend_snapshots(
    db: Session = Depends(get_db_session),
    region_id: Optional[int] = Query(None, description="Optional region filter (national if omitted)"),
    limit: int = Query(50, ge=1, le=200),
):
    """Get the latest trend snapshots from the database."""
    service = TrendService(db)
    try:
        result = service.get_latest_trend_snapshots(
            region_id=region_id, limit=limit
        )
        return result
    finally:
        service.close()


@router.get("/classification")
def get_trend_classification():
    """Get trend classification thresholds."""
    return {
        "thresholds": {
            "emerging_growth": TREND_THRESHOLDS["emerging_growth"],
            "rising_growth": TREND_THRESHOLDS["rising_growth"],
            "declining_growth": TREND_THRESHOLDS["declining_growth"],
            "min_volume": TREND_THRESHOLDS["min_volume"],
        },
        "classifications": [
            {
                "name": "EMERGING",
                "description": "High growth from zero or low baseline",
                "condition": "growth_rate >= 50% or emerging from zero with sufficient volume",
            },
            {
                "name": "RISING",
                "description": "Steady growth",
                "condition": "growth_rate >= 20%",
            },
            {
                "name": "STABLE",
                "description": "Minimal change",
                "condition": "-20% < growth_rate < 20%",
            },
            {
                "name": "DECLINING",
                "description": "Declining volume",
                "condition": "growth_rate <= -20%",
            },
        ],
        "time_windows": list(TIME_WINDOWS.keys()),
    }
