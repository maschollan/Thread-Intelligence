"""Tests for Phase 8 — Rule-based Summary."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database.session import SessionLocal, engine
from app.database.base import Base
from app.api.dependencies import get_db_session
from app.services.summarization.summary_service import (
    SummaryService,
    SUMMARY_TYPES,
    INDIAN_STOPWORDS,
)
from app.models.keyword import Keyword
from app.models.post import Post
from app.models.source import Source
from app.models.post_keyword import PostKeyword
from app.models.region import Region
from app.models.post_location import PostLocation


@pytest.fixture(scope="function")
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def summary_sample_data(db):
    """Create sample data for summary testing."""
    source = Source(name="Test", provider="test", status="active")
    db.add(source)
    db.commit()
    db.refresh(source)

    # Create regions
    regions = []
    for name, rtype in [("Purwokerto", "city"), ("Banyumas", "regency")]:
        r = Region(name=name, region_type=rtype)
        db.add(r)
        regions.append(r)
    db.commit()

    # Create keywords
    keywords = []
    for kw_name in ["teknologi", "politik", "educasi"]:
        kw = Keyword(keyword=kw_name, normalized_keyword=kw_name)
        db.add(kw)
        keywords.append(kw)
    db.commit()

    # Create posts with varied content
    posts = []
    post_contents = [
        "Teknologi informasi berkembang sangat pesat di Indonesia.",
        "Pemrograman Python dengan Framework FastAPI sangat menyenangkan.",
        "Machine learning dan artificial intelligence merupakan masa depan.",
        "Diskusi seputar politik lokal di Purwokerto sangat aktif.",
        "Pemrograman web dengan JavaScript dan React populer di kalangan developer.",
        "Teknologi dan teknologi informasi adalah masa depan bangsa.",
        "Belajar pemrograman Python untuk pemula sangat mudah dipahami.",
        "Kebijakan pendidikan di Banyumas perlu ditingkatkan lagi.",
    ]
    for i, content in enumerate(post_contents):
        post = Post(
            external_id=f"summary_ext_{i}",
            source_id=source.id,
            username=f"user{i}",
            content=content,
            is_reply=False,
        )
        db.add(post)
        posts.append(post)
    db.commit()

    # Create associations: teknologi in posts 0,1,2,5,6; politik in 3; educasi in 2
    assoc_map = {
        0: [0],   # teknologi
        1: [0],   # teknologi
        2: [0, 2], # teknologi, educasi
        3: [1],   # politik
        4: [0],   # teknologi
        5: [0],   # teknologi
        6: [0],   # teknologi
        7: [1],   # politik
    }
    for post_idx, keyword_indices in assoc_map.items():
        for kw_idx in keyword_indices:
            assoc = PostKeyword(
                post_id=posts[post_idx].id,
                keyword_id=keywords[kw_idx].id,
                relevance_score=1.0,
            )
            db.add(assoc)

    # Create post locations: posts 0,1,2 in Purwokerto; posts 3,7 in Banyumas
    loc_map = {
        0: regions[0].id,  # Purwokerto
        1: regions[0].id,
        2: regions[0].id,
        3: regions[1].id,  # Banyumas
        7: regions[1].id,
    }
    for post_idx, region_idx in loc_map.items():
        loc = PostLocation(
            post_id=posts[post_idx].id,
            region_id=region_idx,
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
    }


# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
def test_summary_types():
    assert "general" in SUMMARY_TYPES
    assert "top_five_trending" in SUMMARY_TYPES
    assert "keyword" in SUMMARY_TYPES
    assert "relationship" in SUMMARY_TYPES
    assert "regional" in SUMMARY_TYPES
    assert "national" in SUMMARY_TYPES
    assert len(SUMMARY_TYPES) == 6


def test_indonesian_stopwords():
    assert len(INDIAN_STOPWORDS) > 0
    assert "dan" in INDIAN_STOPWORDS
    assert "yang" in INDIAN_STOPWORDS
    assert "di" in INDIAN_STOPWORDS


# ------------------------------------------------------------------
# Text cleaning tests
# ------------------------------------------------------------------
def test_clean_text(db):
    service = SummaryService(db)
    result = service._clean_text("HALO DUNIA!!!")
    assert result == "halo dunia"

    result = service._clean_text("Cek https://example.com untuk info")
    assert "https://" not in result
    assert "example.com" not in result

    result = service._clean_text("ini adalah sebuah tes")
    assert "ini" not in result
    assert "adalah" not in result
    assert "sebuah" not in result
    assert "tes" in result

    service.close()


def test_split_sentences(db):
    service = SummaryService(db)
    result = service._split_sentences("Ini kalimat pertama. Ini kalimat kedua! Ini kalimat ketiga?")
    assert len(result) == 3
    assert "Ini kalimat pertama" in result[0]
    service.close()


# ------------------------------------------------------------------
# Summary generation tests
# ------------------------------------------------------------------
def test_generate_general_summary(db, summary_sample_data):
    service = SummaryService(db)
    result = service.generate_summary(
        summary_type="general",
        top_n=5,
        max_sentences=3,
        commit=False,
    )
    service.close()

    assert result["summary_type"] == "general"
    assert result["content"] != ""
    assert "Tidak ada data" not in result["content"]
    assert len(result["source_post_ids"]) > 0
    assert result["total_posts_analyzed"] > 0
    assert result["sentence_count"] > 0


def test_generate_national_summary(db, summary_sample_data):
    service = SummaryService(db)
    result = service.generate_summary(
        summary_type="national",
        top_n=5,
        max_sentences=3,
        commit=False,
    )
    service.close()

    assert result["summary_type"] == "national"
    assert result["region_id"] is None
    assert result["content"] != ""
    assert "nasional" in result["content"].lower()


def test_generate_regional_summary(db, summary_sample_data):
    region_id = summary_sample_data["regions"][0].id
    service = SummaryService(db)
    result = service.generate_summary(
        summary_type="regional",
        region_id=region_id,
        top_n=5,
        max_sentences=3,
        commit=False,
    )
    service.close()

    assert result["summary_type"] == "regional"
    assert result["region_id"] == region_id
    assert result["content"] != ""


def test_generate_keyword_summary(db, summary_sample_data):
    keyword_id = summary_sample_data["keywords"][0].id
    service = SummaryService(db)
    result = service.generate_summary(
        summary_type="keyword",
        keyword_id=keyword_id,
        top_n=5,
        max_sentences=3,
        commit=False,
    )
    service.close()

    assert result["summary_type"] == "keyword"
    assert result["keyword_id"] == keyword_id
    assert result["content"] != ""


def test_generate_top_five_trending(db, summary_sample_data):
    service = SummaryService(db)
    result = service.generate_summary(
        summary_type="top_five_trending",
        top_n=5,
        max_sentences=3,
        commit=False,
    )
    service.close()

    assert result["summary_type"] == "top_five_trending"
    assert "trending" in result["content"].lower()


def test_generate_empty_dataset(db):
    service = SummaryService(db)
    result = service.generate_summary(
        summary_type="general",
        top_n=5,
        max_sentences=3,
        commit=False,
    )
    service.close()

    assert result["content"] != ""
    assert result["total_posts_analyzed"] == 0
    assert result["sentence_count"] == 0


def test_generate_invalid_type(db):
    service = SummaryService(db)
    with pytest.raises(ValueError):
        service.generate_summary(
            summary_type="invalid_type",
            top_n=5,
            max_sentences=3,
            commit=False,
        )
    service.close()


# ------------------------------------------------------------------
# Database persistence
# ------------------------------------------------------------------
def test_save_and_get_summary(db, summary_sample_data):
    service = SummaryService(db)
    result = service.generate_summary(
        summary_type="general",
        top_n=5,
        max_sentences=3,
        commit=True,
    )
    service.close()

    assert result["content"] != ""

    # Retrieve latest
    service2 = SummaryService(db)
    latest = service2.get_latest_summary(summary_type="general")
    service2.close()

    assert latest is not None
    assert latest["summary_type"] == "general"
    assert latest["content"] == result["content"]
    assert len(latest["source_post_ids"]) == len(result["source_post_ids"])


def test_get_latest_summary_none(db):
    service = SummaryService(db)
    result = service.get_latest_summary(summary_type="general")
    service.close()
    assert result is None


# ------------------------------------------------------------------
# API route tests
# ------------------------------------------------------------------
def test_api_generate_summary(db, summary_sample_data):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.post(
            "/api/v1/summaries/generate",
            json={"summary_type": "general", "top_n": 5, "max_sentences": 3},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["summary_type"] == "general"
        assert data["content"] != ""
        assert "message" in data
    finally:
        app.dependency_overrides.clear()


def test_api_generate_summary_invalid_type(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.post(
            "/api/v1/summaries/generate",
            json={"summary_type": "invalid_type"},
        )
        assert response.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_api_get_latest_summary(db, summary_sample_data):
    # First generate a summary
    service = SummaryService(db)
    service.generate_summary(
        summary_type="general",
        top_n=5,
        max_sentences=3,
        commit=True,
    )
    service.close()

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/summaries/latest?summary_type=general")
        assert response.status_code == 200
        data = response.json()
        assert data["summary_type"] == "general"
    finally:
        app.dependency_overrides.clear()


def test_api_get_summary_types(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/summaries/types")
        assert response.status_code == 200
        data = response.json()
        assert "summary_types" in data
        assert len(data["summary_types"]) == 6
        assert "descriptions" in data
        assert "note" in data
        assert "No LLM" in data["note"] or "no LLM" in data["note"].lower()
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------
# No LLM constraint
# ------------------------------------------------------------------
def test_no_llm_dependency(db):
    """Verify that summarization does not use any LLM dependency."""
    service = SummaryService(db)
    # Check that the service only uses sklearn TfidfVectorizer, not any LLM
    import inspect
    source = inspect.getsource(service.generate_summary)
    assert "ollama" not in source.lower()
    assert "openai" not in source.lower()
    assert "anthropic" not in source.lower()
    assert "llm" not in source.lower()
    service.close()
