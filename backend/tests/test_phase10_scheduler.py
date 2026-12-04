"""Tests for Phase 10 — Automation / APScheduler."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database.session import SessionLocal, engine
from app.database.base import Base
from app.api.dependencies import get_db_session
from app.models.setting import Setting


@pytest.fixture(scope="function")
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db_session] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


# ------------------------------------------------------------------
# Settings CRUD
# ------------------------------------------------------------------
def test_setting_create_and_get(db):
    s = Setting(setting_key="test_key", setting_value="test_value")
    db.add(s)
    db.commit()
    db.refresh(s)

    found = db.query(Setting).filter(Setting.setting_key == "test_key").first()
    assert found is not None
    assert found.setting_value == "test_value"


def test_setting_unique_key(db):
    s1 = Setting(setting_key="dup_key", setting_value="v1")
    s2 = Setting(setting_key="dup_key", setting_value="v2")
    db.add(s1)
    db.commit()
    db.add(s2)
    with pytest.raises(Exception):
        db.commit()


# ------------------------------------------------------------------
# Automation status endpoint
# ------------------------------------------------------------------
def test_automation_status_default(client):
    response = client.get("/api/v1/automation/status")
    assert response.status_code == 200
    data = response.json()
    assert "automation_enabled" in data
    assert "gathering_interval_minutes" in data
    assert "scheduler_running" in data
    assert "jobs" in data


def test_automation_toggle_enable(client):
    response = client.post("/api/v1/automation/toggle?enable=true")
    assert response.status_code == 200
    data = response.json()
    assert data["automation_enabled"] is True

    # Verify status reflects enabled
    status_resp = client.get("/api/v1/automation/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["automation_enabled"] is True


def test_automation_toggle_disable(client):
    # Enable first
    client.post("/api/v1/automation/toggle?enable=true")

    response = client.post("/api/v1/automation/toggle?enable=false")
    assert response.status_code == 200
    data = response.json()
    assert data["automation_enabled"] is False


def test_automation_update_settings(client):
    response = client.put(
        "/api/v1/automation/settings?gathering_interval_minutes=15"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["gathering_interval_minutes"] == 15


def test_automation_update_settings_min_interval(client):
    response = client.put(
        "/api/v1/automation/settings?gathering_interval_minutes=1"
    )
    assert response.status_code == 422  # FastAPI validation error


# ------------------------------------------------------------------
# Gathering endpoints
# ------------------------------------------------------------------
def test_gathering_start(client):
    response = client.post("/api/v1/gathering/start")
    assert response.status_code == 202
    data = response.json()
    assert "job_id" in data
    assert "status" in data


def test_gathering_status(client):
    response = client.get("/api/v1/gathering/status")
    assert response.status_code == 200
    data = response.json()
    assert "scheduler_running" in data
    assert "jobs" in data


def test_gathering_history(client):
    response = client.get("/api/v1/gathering/history?limit=10")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


def test_gathering_job_not_found(client):
    response = client.get("/api/v1/gathering/99999")
    assert response.status_code == 404


# ------------------------------------------------------------------
# Full pipeline
# ------------------------------------------------------------------
def test_full_pipeline(client):
    response = client.post("/api/v1/automation/full-pipeline")
    assert response.status_code == 202
    data = response.json()
    assert "status" in data
    assert "stages" in data
    assert data["status"] in ("COMPLETED", "PARTIAL")


# ------------------------------------------------------------------
# Trigger job
# ------------------------------------------------------------------
def test_trigger_job_not_found(client):
    response = client.post("/api/v1/automation/trigger/nonexistent_job")
    assert response.status_code == 404


__all__ = []
