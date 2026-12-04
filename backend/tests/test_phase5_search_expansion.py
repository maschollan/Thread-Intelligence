"""Tests for Phase 5 — Keyword Search Expansion."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database.session import SessionLocal, engine
from app.database.base import Base
from app.api.dependencies import get_db_session
from app.services.keywords.search_expansion_service import (
    SearchExpansionService,
    SEARCH_STATUSES,
    DEFAULT_REQUEST_BUDGET,
    DEFAULT_MAX_POSTS_PER_KEYWORD,
    DEFAULT_THROTTLE_DELAY_SECONDS,
)
from app.models.keyword import Keyword
from app.models.search_job import SearchJob
from app.models.post import Post
from app.models.source import Source
from app.models.post_keyword import PostKeyword


@pytest.fixture(scope="function")
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def sample_keyword(db):
    """Create a sample keyword for tests."""
    kw = Keyword(keyword="test keyword", normalized_keyword="test keyword")
    db.add(kw)
    db.commit()
    db.refresh(kw)
    return kw


# ------------------------------------------------------------------
# Search statuses
# ------------------------------------------------------------------
def test_search_statuses_defined():
    assert "NOT_STARTED" in SEARCH_STATUSES
    assert "QUEUED" in SEARCH_STATUSES
    assert "RUNNING" in SEARCH_STATUSES
    assert "COMPLETED" in SEARCH_STATUSES
    assert "PARTIAL" in SEARCH_STATUSES
    assert "FAILED" in SEARCH_STATUSES
    assert len(SEARCH_STATUSES) == 6


# ------------------------------------------------------------------
# SearchExpansionService tests
# ------------------------------------------------------------------
def test_create_and_get_search_job(db, sample_keyword):
    service = SearchExpansionService(db)
    job = service.create_search_job(keyword_id=sample_keyword.id, status="NOT_STARTED")
    assert job.id is not None
    assert job.keyword_id == sample_keyword.id
    assert job.status == "NOT_STARTED"

    fetched = service.get_search_job(job.id)
    assert fetched is not None
    assert fetched.id == job.id
    service.close()


def test_update_job_status(db, sample_keyword):
    service = SearchExpansionService(db)
    job = service.create_search_job(keyword_id=sample_keyword.id, status="NOT_STARTED")

    updated = service.update_job_status(job, status="RUNNING")
    assert updated.status == "RUNNING"
    assert updated.started_at is not None

    updated = service.update_job_status(job, status="COMPLETED", total_results=10)
    assert updated.status == "COMPLETED"
    assert updated.completed_at is not None
    assert updated.total_results == 10
    service.close()


def test_update_job_invalid_status(db, sample_keyword):
    service = SearchExpansionService(db)
    job = service.create_search_job(keyword_id=sample_keyword.id, status="NOT_STARTED")

    with pytest.raises(ValueError):
        service.update_job_status(job, status="INVALID_STATUS")
    service.close()


def test_get_all_search_jobs(db, sample_keyword):
    service = SearchExpansionService(db)
    service.create_search_job(keyword_id=sample_keyword.id, status="COMPLETED")
    service.create_search_job(keyword_id=sample_keyword.id, status="RUNNING")
    service.create_search_job(keyword_id=sample_keyword.id, status="FAILED")

    jobs = service.get_all_search_jobs()
    assert len(jobs) == 3
    service.close()


def test_get_search_jobs_for_keyword(db, sample_keyword):
    service = SearchExpansionService(db)
    service.create_search_job(keyword_id=sample_keyword.id, status="COMPLETED")
    service.create_search_job(keyword_id=sample_keyword.id, status="FAILED")

    # Another keyword
    kw2 = Keyword(keyword="other kw", normalized_keyword="other kw")
    db.add(kw2)
    db.commit()
    db.refresh(kw2)
    service.create_search_job(keyword_id=kw2.id, status="RUNNING")

    jobs = service.get_search_jobs_for_keyword(sample_keyword.id)
    assert len(jobs) == 2
    assert all(j.keyword_id == sample_keyword.id for j in jobs)
    service.close()


def test_defaults():
    assert DEFAULT_REQUEST_BUDGET == 100
    assert DEFAULT_MAX_POSTS_PER_KEYWORD == 25
    assert DEFAULT_THROTTLE_DELAY_SECONDS == 1.0


# ------------------------------------------------------------------
# Search keyword with no client (import-based workflow)
# ------------------------------------------------------------------
def test_search_keyword_no_client(db, sample_keyword):
    service = SearchExpansionService(db)
    import asyncio

    result = asyncio.run(service.search_keyword(keyword_id=sample_keyword.id, max_posts=10, client=None))
    service.close()

    assert result["keyword_id"] == sample_keyword.id
    assert result["keyword"] == "test keyword"
    assert result["status"] == "PARTIAL"
    assert result["posts_collected"] == 0
    assert "no Threads API client available" in result["message"]


def test_search_keyword_not_found(db):
    service = SearchExpansionService(db)
    import asyncio

    result = asyncio.run(service.search_keyword(keyword_id=99999, max_posts=10, client=None))
    service.close()

    assert result["status"] == "FAILED"
    assert "not found" in result["error"]


# ------------------------------------------------------------------
# Search all keywords
# ------------------------------------------------------------------
def test_search_all_no_keywords(db):
    service = SearchExpansionService(db)
    import asyncio

    result = asyncio.run(service.search_all_keywords(client=None))
    service.close()

    assert result["status"] == "COMPLETED"
    assert result["total_keywords"] == 0
    assert result["results"] == []


def test_search_all_with_keywords(db):
    # Create keywords
    for i in range(3):
        kw = Keyword(keyword=f"keyword {i}", normalized_keyword=f"keyword {i}")
        db.add(kw)
    db.commit()

    service = SearchExpansionService(db)
    import asyncio

    result = asyncio.run(
        service.search_all_keywords(
            request_budget=10,
            max_posts_per_keyword=5,
            throttle_delay=0,
            client=None,
        )
    )
    service.close()

    assert result["status"] == "COMPLETED"
    assert result["total_keywords"] == 3
    assert result["searched_count"] == 3
    assert result["budget_remaining"] == 7  # 10 - 3
    assert len(result["results"]) == 3
    assert all(r["status"] == "PARTIAL" for r in result["results"])


# ------------------------------------------------------------------
# API route tests
# ------------------------------------------------------------------
def test_api_search_keyword_endpoint(db, sample_keyword):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.post(f"/api/v1/keywords/{sample_keyword.id}/search?max_posts=5")
        assert response.status_code == 200
        data = response.json()
        assert data["keyword_id"] == sample_keyword.id
        assert data["status"] == "PARTIAL"
    finally:
        app.dependency_overrides.clear()


def test_api_search_keyword_not_found(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.post("/api/v1/keywords/99999/search")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_api_search_all_endpoint(db):
    # Create keywords
    for i in range(2):
        kw = Keyword(keyword=f"search all {i}", normalized_keyword=f"search all {i}")
        db.add(kw)
    db.commit()

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.post("/api/v1/keywords/search-all?request_budget=10")
        assert response.status_code == 200
        data = response.json()
        assert data["total_keywords"] == 2
        assert data["searched_count"] == 2
        assert data["budget_remaining"] == 8
    finally:
        app.dependency_overrides.clear()


def test_api_list_search_jobs(db, sample_keyword):
    keyword_id = sample_keyword.id  # capture before commit expires object
    job = SearchJob(keyword_id=keyword_id, status="COMPLETED", total_results=5)
    db.add(job)
    db.commit()

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/keywords/search-jobs")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["keyword_id"] == keyword_id
        assert data[0]["status"] == "COMPLETED"
        assert data[0]["total_results"] == 5
    finally:
        app.dependency_overrides.clear()


def test_api_get_search_job(db, sample_keyword):
    keyword_id = sample_keyword.id
    job = SearchJob(keyword_id=keyword_id, status="RUNNING", total_results=3)
    db.add(job)
    db.commit()
    db.refresh(job)

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get(f"/api/v1/keywords/search-jobs/{job.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == job.id
        assert data["status"] == "RUNNING"
    finally:
        app.dependency_overrides.clear()


def test_api_get_search_job_not_found(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/keywords/search-jobs/99999")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_api_get_keyword_search_jobs(db, sample_keyword):
    keyword_id = sample_keyword.id
    job1 = SearchJob(keyword_id=keyword_id, status="COMPLETED")
    job2 = SearchJob(keyword_id=keyword_id, status="FAILED")
    db.add(job1)
    db.add(job2)
    db.commit()

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get(f"/api/v1/keywords/{keyword_id}/search-jobs")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert all(j["keyword_id"] == keyword_id for j in data)
    finally:
        app.dependency_overrides.clear()


def test_api_get_keyword_search_jobs_keyword_not_found(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/keywords/99999/search-jobs")
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


# ------------------------------------------------------------------
# Deduplication: post associated with keyword not duplicated
# ------------------------------------------------------------------
def test_post_keyword_association_no_duplicate(db):
    source = Source(name="Test", provider="test", status="active")
    db.add(source)
    db.commit()
    db.refresh(source)

    post = Post(
        external_id="ext_dedup",
        source_id=source.id,
        username="user",
        content="Test content",
        is_reply=False,
    )
    db.add(post)
    db.commit()
    db.refresh(post)

    keyword = Keyword(keyword="dedup kw", normalized_keyword="dedup kw")
    db.add(keyword)
    db.commit()
    db.refresh(keyword)

    service = SearchExpansionService(db)
    service._associate_post_keyword(post.id, keyword.id)
    service._associate_post_keyword(post.id, keyword.id)  # duplicate
    service.db.commit()
    # Don't close service here — it shares the db session with the test

    count = (
        db.query(PostKeyword)
        .filter_by(post_id=post.id, keyword_id=keyword.id)
        .count()
    )
    assert count == 1  # No duplicate association
    service.close()
