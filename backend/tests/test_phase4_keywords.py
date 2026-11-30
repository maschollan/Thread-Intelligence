"""Tests for Phase 4 — NLP and Keyword Discovery."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database.session import SessionLocal, engine
from app.database.base import Base
from app.api.dependencies import get_db_session
from app.services.keywords.keyword_service import KeywordDiscoveryService, DEFAULT_TOP_N
from app.services.processing.text_cleaner import clean_for_nlp, remove_urls, normalize_whitespace, extract_hashtags
from app.services.processing.stopwords import INDONESIAN_STOPWORDS
from app.services.processing.stemmer import get_stemmer, stem_text
from app.models.post import Post
from app.models.reply import Reply
from app.models.source import Source


@pytest.fixture(scope="function")
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


# ------------------------------------------------------------------
# Text cleaner tests
# ------------------------------------------------------------------
def test_remove_urls():
    text = "Check out https://example.com/page for more info www.test.com"
    result = remove_urls(text)
    assert "https://" not in result
    assert "www.test.com" not in result
    assert "Check out" in result


def test_normalize_whitespace():
    text = "hello    world\n\nnew   line"
    result = normalize_whitespace(text)
    assert result == "hello world new line"


def test_extract_hashtags():
    text = "Belajar #teknologi dan #AI di Indonesia #machine_learning"
    tags = extract_hashtags(text)
    assert "teknologi" in tags
    assert "AI" in tags
    assert "machine_learning" in tags


def test_clean_for_nlp_lowercase():
    result = clean_for_nlp("HALO DUNIA")
    assert result == "halo dunia"


def test_clean_for_nlp_removes_stopwords():
    result = clean_for_nlp("ini adalah sebuah buku yang bagus")
    assert "ini" not in result
    assert "adalah" not in result
    assert "sebuah" not in result
    assert "yang" not in result
    assert "buku" in result


def test_indonesian_stopwords_not_empty():
    assert len(INDONESIAN_STOPWORDS) > 0
    assert "dan" in INDONESIAN_STOPWORDS
    assert "yang" in INDONESIAN_STOPWORDS


# ------------------------------------------------------------------
# Stemmer tests
# ------------------------------------------------------------------
def test_stemmer_basic():
    stemmer = get_stemmer()
    result = stemmer.stem("membaca")
    assert result == "baca" or len(result) <= len("membaca")


def test_stem_text_convenience():
    result = stem_text("membaca buku yang bagus")
    assert isinstance(result, str)
    assert len(result) > 0


# ------------------------------------------------------------------
# Keyword discovery tests
# ------------------------------------------------------------------
def test_discover_keywords_empty(db):
    service = KeywordDiscoveryService(db)
    result = service.discover_keywords(texts=[], top_n=5)
    service.close()
    assert result["keywords"] == []
    assert result["batch_id"] is None
    assert result["total_texts_analyzed"] == 0


def test_discover_keywords_with_texts(db):
    service = KeywordDiscoveryService(db)
    texts = [
        "Teknologi informasi berkembang sangat pesat di Indonesia",
        "Pemrograman Python dengan FastAPI adalah hal yang menyenangkan",
        "Machine learning dan artificial intelligence merupakan masa depan",
        "Teknologi informasi dan teknologi komunikasi saling terkait",
        "Belajar pemrograman Python untuk pemula",
    ]
    result = service.discover_keywords(texts=texts, top_n=5, commit=False)
    service.close()

    assert result["total_texts_analyzed"] == 5
    assert len(result["keywords"]) <= 5
    assert len(result["keywords"]) > 0

    # Check structure
    kw = result["keywords"][0]
    assert "keyword" in kw
    assert "normalized_keyword" in kw
    assert "relevance_score" in kw
    assert "frequency" in kw
    assert "unique_post_count" in kw


def test_discover_keywords_deterministic(db):
    """Same input should produce same output (deterministic)."""
    service = KeywordDiscoveryService(db)
    texts = [
        "Teknologi informasi berkembang pesat",
        "Pemrograman Python dengan Framework",
        "Machine learning dan artificial intelligence",
    ]
    result1 = service.discover_keywords(texts=texts, top_n=5, commit=False)
    result2 = service.discover_keywords(texts=texts, top_n=5, commit=False)
    service.close()

    # Compare keyword names and scores (timestamps will differ)
    kw1 = [(k["keyword"], k["normalized_keyword"], k["relevance_score"]) for k in result1["keywords"]]
    kw2 = [(k["keyword"], k["normalized_keyword"], k["relevance_score"]) for k in result2["keywords"]]
    assert kw1 == kw2


def test_discover_keywords_top_n_limit(db):
    """Should not return more than top_n keywords."""
    service = KeywordDiscoveryService(db)
    texts = [
        "kata satu kata dua kata tiga kata empat kata lima",
        "kata enam kata tujuan kata delapan kata sembilan kata sepuluh",
    ] * 10
    result = service.discover_keywords(texts=texts, top_n=3, commit=False)
    service.close()

    assert len(result["keywords"]) <= 3


def test_discover_keywords_fewer_than_20_allowed(db):
    """Fewer than 20 results allowed when evidence is insufficient."""
    service = KeywordDiscoveryService(db)
    texts = ["hanya satu kata unik"]
    result = service.discover_keywords(texts=texts, top_n=20, commit=False)
    service.close()

    assert len(result["keywords"]) <= 20
    assert len(result["keywords"]) >= 1


# ------------------------------------------------------------------
# API route tests
# ------------------------------------------------------------------
def test_api_keywords_discover_empty(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.post("/api/v1/keywords/discover", json={"top_n": 5})
        assert response.status_code == 200
        data = response.json()
        assert "keywords" in data
        assert "total_texts_analyzed" in data
        assert "message" in data
    finally:
        app.dependency_overrides.clear()


def test_api_keywords_list_empty(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/keywords?limit=5")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    finally:
        app.dependency_overrides.clear()


def test_api_keywords_discover_with_data(db):
    """Import data then discover keywords."""
    # Create source and posts
    source = Source(name="Test", provider="test", status="active")
    db.add(source)
    db.flush()

    posts = [
        Post(
            external_id="ext_1",
            source_id=source.id,
            username="user1",
            content="Teknologi informasi berkembang pesat di Indonesia",
            is_reply=False,
        ),
        Post(
            external_id="ext_2",
            source_id=source.id,
            username="user2",
            content="Pemrograman Python dan machine learning",
            is_reply=False,
        ),
        Post(
            external_id="ext_3",
            source_id=source.id,
            username="user3",
            content="Teknologi dan teknologi informasi adalah masa depan",
            is_reply=False,
        ),
    ]
    for p in posts:
        db.add(p)
    db.commit()

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.post("/api/v1/keywords/discover", json={"top_n": 5})
        assert response.status_code == 200
        data = response.json()
        assert data["total_texts_analyzed"] == 3
        assert len(data["keywords"]) > 0
        assert len(data["keywords"]) <= 5

        # Check that "teknologi" appears as a keyword (it appears in multiple posts)
        keywords_found = [k["keyword"].lower() for k in data["keywords"]]
        # "teknologi" should be among top keywords due to frequency
        assert any("teknologi" in kw for kw in keywords_found), f"Expected 'teknologi' in {keywords_found}"
    finally:
        app.dependency_overrides.clear()


def test_api_keyword_posts_not_found(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/keywords/99999/posts")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_default_top_n_constant():
    assert DEFAULT_TOP_N == 20
