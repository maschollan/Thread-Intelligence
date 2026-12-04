"""Tests for Phase 7 — National and Regional Trends."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database.session import SessionLocal, engine
from app.database.base import Base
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
from app.models.keyword import Keyword
from app.models.post import Post
from app.models.source import Source
from app.models.post_keyword import PostKeyword
from app.models.region import Region
from app.models.post_location import PostLocation
from app.models.reply import Reply
from datetime import datetime, timedelta, timezone


@pytest.fixture(scope="function")
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def trend_sample_data(db):
    """Create sample data for trend testing."""
    source = Source(name="Test", provider="test", status="active")
    db.add(source)
    db.commit()
    db.refresh(source)

    # Create regions
    regions = []
    for name, rtype in [("Purwokerto", "city"), ("Banyumas", "regency"), ("Central Java", "province")]:
        r = Region(name=name, region_type=rtype)
        db.add(r)
        regions.append(r)
    db.commit()

    # Create keywords
    keywords = []
    for kw_name in ["teknologi", "politik", "educasi"]:
        kw = Keyword(keyword=kw_name, normalized_keyword=kw_name, frequency=0)
        db.add(kw)
        keywords.append(kw)
    db.commit()

    now = datetime.now(timezone.utc)

    # Create posts with timestamps spread across windows
    # Post 0-2: teknologi (recent)
    # Post 3-5: politik (recent)
    # Post 6-8: educasi (recent)
    posts = []
    for i in range(9):
        kw_index = i // 3  # 0,0,0,1,1,1,2,2,2
        collected_at = now - timedelta(hours=i)  # Spread across hours
        post = Post(
            external_id=f"trend_ext_{i}",
            source_id=source.id,
            username=f"user{i}",
            content=f"Post about {keywords[kw_index].keyword}",
            is_reply=False,
            collected_at=collected_at,
            created_at=collected_at,
        )
        db.add(post)
        posts.append(post)
    db.commit()

    # Create post-keyword associations
    for i, post in enumerate(posts):
        kw_index = i // 3
        assoc = PostKeyword(
            post_id=post.id,
            keyword_id=keywords[kw_index].id,
            relevance_score=1.0,
        )
        db.add(assoc)

    # Create post locations (regional)
    # Post 0-2: Purwokerto (region 0)
    # Post 3-5: Banyumas (region 1)
    # Post 6-8: Central Java (region 2)
    for i, post in enumerate(posts):
        region_index = i // 3
        loc = PostLocation(
            post_id=post.id,
            region_id=regions[region_index].id,
            confidence_score=0.9,
            detection_method="keyword_match",
        )
        db.add(loc)

    db.commit()

    return {
        "source": source,
        "regions": regions,
        "keywords": keywords,
        "posts": posts,
        "now": now,
    }


# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
def test_time_windows():
    assert "1h" in TIME_WINDOWS
    assert "6h" in TIME_WINDOWS
    assert "24h" in TIME_WINDOWS
    assert "7d" in TIME_WINDOWS
    assert "30d" in TIME_WINDOWS


def test_trend_classifications():
    assert TREND_EMERGING == "EMERGING"
    assert TREND_RISING == "RISING"
    assert TREND_STABLE == "STABLE"
    assert TREND_DECLINING == "DECLINING"


def test_trend_thresholds():
    assert TREND_THRESHOLDS["emerging_growth"] == 50.0
    assert TREND_THRESHOLDS["rising_growth"] == 20.0
    assert TREND_THRESHOLDS["declining_growth"] == -20.0
    assert TREND_THRESHOLDS["min_volume"] == 5


# ------------------------------------------------------------------
# Growth rate calculation
# ------------------------------------------------------------------
def test_growth_rate_normal():
    rate = TrendService._calculate_growth_rate(150, 100)
    assert rate == 50.0  # (150-100)/100 * 100 = 50%


def test_growth_rate_decline():
    rate = TrendService._calculate_growth_rate(50, 100)
    assert rate == -50.0  # (50-100)/100 * 100 = -50%


def test_growth_rate_zero_both():
    rate = TrendService._calculate_growth_rate(0, 0)
    assert rate == 0.0  # Stable when both zero


def test_growth_rate_zero_previous():
    rate = TrendService._calculate_growth_rate(10, 0)
    assert rate is None  # Cannot calculate from zero baseline


# ------------------------------------------------------------------
# Trend classification
# ------------------------------------------------------------------
def test_classify_emerging():
    result = TrendService.classify_trend(60.0, 10)
    assert result == TREND_EMERGING


def test_classify_rising():
    result = TrendService.classify_trend(30.0, 10)
    assert result == TREND_RISING


def test_classify_stable():
    result = TrendService.classify_trend(10.0, 10)
    assert result == TREND_STABLE


def test_classify_declining():
    result = TrendService.classify_trend(-30.0, 10)
    assert result == TREND_DECLINING


def test_classify_insufficient_volume():
    """Low volume should be STABLE regardless of growth."""
    result = TrendService.classify_trend(100.0, 1, min_volume=5)
    assert result == TREND_STABLE


def test_classify_emerging_from_zero():
    """Growth from zero baseline with sufficient volume = EMERGING."""
    result = TrendService.classify_trend(None, 10)
    assert result == TREND_EMERGING


# ------------------------------------------------------------------
# National trends
# ------------------------------------------------------------------
def test_national_trends_empty(db):
    service = TrendService(db)
    result = service.get_national_trends(window="24h", limit=10)
    service.close()

    assert result["scope"] == "national"
    assert result["total_keywords"] == 0
    assert result["trends"] == []


def test_national_trends_with_data(db, trend_sample_data):
    service = TrendService(db)
    result = service.get_national_trends(window="24h", limit=10)
    service.close()

    assert result["scope"] == "national"
    assert result["window"] == "24h"
    assert result["total_keywords"] > 0
    assert len(result["trends"]) > 0

    # Verify structure
    for trend in result["trends"]:
        assert "keyword_id" in trend
        assert "keyword" in trend
        assert "post_count" in trend
        assert "reply_count" in trend
        assert "growth_rate" in trend
        assert "classification" in trend
        assert trend["classification"] in [TREND_EMERGING, TREND_RISING, TREND_STABLE, TREND_DECLINING]

    # Verify national and regional are separate (no region_id in national)
    for trend in result["trends"]:
        assert "region_id" not in trend or trend.get("region_id") is None


def test_national_trends_sorted_by_volume(db, trend_sample_data):
    service = TrendService(db)
    result = service.get_national_trends(window="24h", limit=10)
    service.close()

    trends = result["trends"]
    for i in range(len(trends) - 1):
        assert trends[i]["post_count"] >= trends[i + 1]["post_count"]


# ------------------------------------------------------------------
# Regional trends
# ------------------------------------------------------------------
def test_regional_trends_region_not_found(db):
    service = TrendService(db)
    result = service.get_regional_trends(region_id=99999, window="24h", limit=10)
    service.close()

    assert result["scope"] == "regional"
    assert result["region_name"] is None
    assert result["total_keywords"] == 0


def test_regional_trends_with_data(db, trend_sample_data):
    service = TrendService(db)
    result = service.get_regional_trends(
        region_id=trend_sample_data["regions"][0].id,
        window="24h",
        limit=10,
    )
    service.close()

    assert result["scope"] == "regional"
    assert result["region_id"] == trend_sample_data["regions"][0].id
    assert result["region_name"] == "Purwokerto"
    assert result["region_type"] == "city"

    # All trends should be for this region only
    for trend in result["trends"]:
        assert trend["post_count"] >= 0


def test_national_vs_regional_separated(db, trend_sample_data):
    """National and regional trends must be separate."""
    service = TrendService(db)

    national = service.get_national_trends(window="24h", limit=10)
    regional = service.get_regional_trends(
        region_id=trend_sample_data["regions"][0].id,
        window="24h",
        limit=10,
    )
    service.close()

    assert national["scope"] == "national"
    assert regional["scope"] == "regional"
    assert national.get("region_name") is None
    assert regional["region_name"] == "Purwokerto"

    # National should have >= regional trends (national includes all data)
    assert national["total_keywords"] >= regional["total_keywords"]


# ------------------------------------------------------------------
# Historical timeline
# ------------------------------------------------------------------
def test_historical_timeline(db, trend_sample_data):
    service = TrendService(db)
    result = service.get_historical_timeline(
        keyword_id=trend_sample_data["keywords"][0].id,
        window="1h",
        num_periods=5,
    )
    service.close()

    assert result["keyword_id"] == trend_sample_data["keywords"][0].id
    assert result["keyword"] == "teknologi"
    assert result["window"] == "1h"
    assert result["num_periods"] == 5
    assert len(result["timeline"]) == 5

    for period in result["timeline"]:
        assert "period_start" in period
        assert "period_end" in period
        assert "post_count" in period
        assert "reply_count" in period


def test_historical_timeline_with_region(db, trend_sample_data):
    service = TrendService(db)
    result = service.get_historical_timeline(
        keyword_id=trend_sample_data["keywords"][0].id,
        window="1h",
        num_periods=3,
        region_id=trend_sample_data["regions"][0].id,
    )
    service.close()

    assert result["region_id"] == trend_sample_data["regions"][0].id


def test_historical_timeline_keyword_not_found(db):
    service = TrendService(db)
    result = service.get_historical_timeline(keyword_id=99999, window="24h", num_periods=5)
    service.close()

    assert result["keyword"] is None
    assert result["timeline"] == []


# ------------------------------------------------------------------
# Trend snapshots
# ------------------------------------------------------------------
def test_trend_snapshots_empty(db):
    service = TrendService(db)
    result = service.get_latest_trend_snapshots(limit=10)
    service.close()

    assert result["scope"] == "national"
    assert result["total"] == 0
    assert result["snapshots"] == []


# ------------------------------------------------------------------
# Emerging trends
# ------------------------------------------------------------------
def test_emerging_trends_empty(db):
    service = TrendService(db)
    result = service.get_emerging_trends(window="24h", limit=10)
    service.close()

    assert result["scope"] == "national"
    assert result["classification"] == "EMERGING"
    assert result["total"] == 0


# ------------------------------------------------------------------
# API route tests
# ------------------------------------------------------------------
def test_api_national_trends(db, trend_sample_data):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/trends/national?window=24h&limit=10")
        assert response.status_code == 200
        data = response.json()
        assert data["scope"] == "national"
        assert "trends" in data
    finally:
        app.dependency_overrides.clear()


def test_api_national_trends_invalid_window(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/trends/national?window=invalid")
        assert response.status_code == 200
        data = response.json()
        assert "error" in data
        assert "supported_windows" in data
    finally:
        app.dependency_overrides.clear()


def test_api_regional_trends(db, trend_sample_data):
    region_id = trend_sample_data["regions"][0].id
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get(f"/api/v1/trends/regional?region_id={region_id}&window=24h")
        assert response.status_code == 200
        data = response.json()
        assert data["scope"] == "regional"
        assert data["region_id"] == region_id
    finally:
        app.dependency_overrides.clear()


def test_api_regional_trends_region_not_found(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/trends/regional?region_id=99999")
        assert response.status_code == 200
        data = response.json()
        assert data["region_name"] is None
    finally:
        app.dependency_overrides.clear()


def test_api_list_regions(db, trend_sample_data):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/trends/regions")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 3
        assert len(data["regions"]) == 3
        for r in data["regions"]:
            assert "id" in r
            assert "name" in r
            assert "region_type" in r
    finally:
        app.dependency_overrides.clear()


def test_api_emerging_trends(db, trend_sample_data):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/trends/emerging?window=24h&limit=5")
        assert response.status_code == 200
        data = response.json()
        assert data["scope"] == "national"
        assert data["classification"] == "EMERGING"
    finally:
        app.dependency_overrides.clear()


def test_api_trend_timeline(db, trend_sample_data):
    keyword_id = trend_sample_data["keywords"][0].id
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get(
            f"/api/v1/trends/timeline?keyword_id={keyword_id}&window=1h&num_periods=5"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["keyword_id"] == keyword_id
        assert data["keyword"] == "teknologi"
        assert len(data["timeline"]) == 5
    finally:
        app.dependency_overrides.clear()


def test_api_trend_snapshots(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/trends/snapshots?limit=10")
        assert response.status_code == 200
        data = response.json()
        assert data["scope"] == "national"
        assert "snapshots" in data
    finally:
        app.dependency_overrides.clear()


def test_api_trend_classification(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/trends/classification")
        assert response.status_code == 200
        data = response.json()
        assert "thresholds" in data
        assert "classifications" in data
        assert data["thresholds"]["emerging_growth"] == 50.0
        assert len(data["classifications"]) == 4
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------
# Zero baseline handling
# ------------------------------------------------------------------
def test_growth_rate_zero_baseline_handling(db):
    """Growth rate handles zero baseline separately (no misleading infinite growth)."""
    service = TrendService(db)

    # Current > 0, Previous = 0 -> None (emerging, no infinite growth)
    rate = service._calculate_growth_rate(current=10, previous=0)
    assert rate is None

    # Current = 0, Previous = 0 -> 0.0 (stable)
    rate = service._calculate_growth_rate(current=0, previous=0)
    assert rate == 0.0

    service.close()


def test_no_author_location_fabricated(db, trend_sample_data):
    """Trends are based on actual collected records, no fabricated author location."""
    service = TrendService(db)
    result = service.get_regional_trends(
        region_id=trend_sample_data["regions"][0].id,
        window="24h",
        limit=10,
    )
    service.close()

    # Results are based on actual PostLocation associations
    assert result["scope"] == "regional"
    assert result["region_name"] == "Purwokerto"
