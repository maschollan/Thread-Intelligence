"""Tests for import service and deduplication (Phase 2)."""

import io
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database.session import SessionLocal, engine
from app.database.base import Base
from app.api.dependencies import get_db_session
from app.services.import_service import ImportService
from app.models.post import Post
from app.models.source import Source


@pytest.fixture(scope="function")
def db():
    """Create a fresh SQLite DB for each test."""
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


def test_import_csv_basic(db):
    """CSV import inserts rows and skips duplicates."""
    csv_content = (
        b"external_id,username,content,permalink,media_type,is_reply,likes_count,replies_count\n"
        b"ext_001,user_a,Post satu,https://t.co/1,text,false,5,1\n"
        b"ext_002,user_b,Post dua,https://t.co/2,text,false,10,2\n"
        b"ext_001,user_a,Duplikat,https://t.co/1,text,false,5,1\n"
    )
    service = ImportService(db)
    result = service.import_from_csv(csv_content)

    assert result["total_rows"] == 3
    assert result["inserted"] == 2
    assert result["duplicates_skipped"] == 1
    assert result["errors"] == 0

    # Verify dedup in DB
    count = db.query(Post).filter(Post.external_id == "ext_001").count()
    assert count == 1


def test_import_json_basic(db):
    """JSON import inserts rows."""
    json_content = b'''[
        {"external_id": "j1", "username": "u1", "content": "JSON post one"},
        {"external_id": "j2", "username": "u2", "content": "JSON post two"}
    ]'''
    service = ImportService(db)
    result = service.import_from_json(json_content)

    assert result["total_rows"] == 2
    assert result["inserted"] == 2
    assert result["duplicates_skipped"] == 0


def test_import_dedup_across_formats(db):
    """Duplicate external_id skipped across CSV then JSON."""
    csv_content = b"external_id,username,content\nshared_id,u,CSV post\n"
    json_content = b'''[{"external_id": "shared_id", "username": "u", "content": "JSON post"}]'''
    service = ImportService(db)
    r1 = service.import_from_csv(csv_content)
    r2 = service.import_from_json(json_content)

    assert r1["inserted"] == 1
    assert r2["inserted"] == 0
    assert r2["duplicates_skipped"] == 1


def test_import_missing_content_rejected(db):
    """Rows without content are rejected as errors."""
    csv_content = b"external_id,username,content\next_1,u,\n"
    service = ImportService(db)
    result = service.import_from_csv(csv_content)

    assert result["inserted"] == 0
    assert result["errors"] == 1


def test_preview_csv(db):
    """CSV preview returns columns and sample rows."""
    csv_content = b"external_id,username,content\next_1,u,Post one\next_2,v,Post two\n"
    service = ImportService(db)
    preview = service.preview_csv(csv_content)

    assert preview["total_rows"] == 2
    assert "external_id" in preview["detected_columns"]
    assert "content" in preview["detected_columns"]
    assert len(preview["sample"]) == 2


def test_api_list_posts(db):
    """GET /api/v1/posts returns paginated list."""
    from fastapi.testclient import TestClient

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/posts?page=1&page_size=5")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
    finally:
        app.dependency_overrides.clear()


def test_api_health(db):
    """GET /health returns healthy."""
    from fastapi.testclient import TestClient

    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
    finally:
        app.dependency_overrides.clear()
