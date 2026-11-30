"""Tests for Phase 3 — Threads API Integration (OAuth + client)."""

import base64
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.database.session import SessionLocal, engine
from app.database.base import Base
from app.api.dependencies import get_db_session
from app.services.oauth_service import OAuthService
from app.services.gathering.threads_client import ThreadsClient, ThreadsApiError
from app.models.oauth_token import OAuthToken
from app.models.api_permission import ApiPermission


@pytest.fixture(scope="function")
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def oauth_service(db):
    return OAuthService(db)


# ------------------------------------------------------------------
# OAuthService tests
# ------------------------------------------------------------------
def test_oauth_save_and_get_token(oauth_service):
    token = oauth_service.save_token(
        user_id="user_1",
        access_token="access_token_123",
        expires_in=3600,
        scope="threads_keyword_search",
    )
    assert token.user_id == "user_1"
    assert token.access_token_encrypted != "access_token_123"  # encrypted

    # Decrypt via get_access_token
    decrypted = oauth_service.get_access_token("user_1")
    assert decrypted == "access_token_123"

    # Token should not be exposed in plain text from model directly
    stored = oauth_service.get_token("user_1")
    assert stored.access_token_encrypted != "access_token_123"


def test_oauth_token_expiry(oauth_service):
    # Token already expired
    oauth_service.save_token(
        user_id="user_exp",
        access_token="expired_token",
        expires_in=-100,  # already expired
    )
    assert oauth_service.get_access_token("user_exp") is None
    assert oauth_service.is_token_valid("user_exp") is False


def test_oauth_revoke_token(oauth_service):
    oauth_service.save_token(user_id="user_rev", access_token="tok_rev")
    assert oauth_service.is_token_valid("user_rev") is True
    assert oauth_service.revoke_token("user_rev") is True
    assert oauth_service.is_token_valid("user_rev") is False


def test_oauth_permission_upsert_and_check(oauth_service):
    perm = oauth_service.upsert_permission(
        permission_name="threads_keyword_search",
        granted=True,
        status="GRANTED",
        notes="Approved",
    )
    assert perm.permission_name == "threads_keyword_search"
    assert perm.granted is True
    assert oauth_service.has_permission("threads_keyword_search") is True
    assert oauth_service.has_permission("nonexistent_perm") is False


# ------------------------------------------------------------------
# ThreadsClient tests (mocked HTTPX)
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_threads_client_exchange_code_for_token(db):
    oauth = OAuthService(db)
    client = ThreadsClient(oauth_service=oauth, user_id="user_client")

    mock_response = AsyncMock()
    mock_response.is_success = True
    mock_response.json.return_value = {
        "access_token": "short_lived_token",
        "token_type": "Bearer",
        "expires_in": 3600,
        "scope": "threads_keyword_search",
    }

    with patch.object(client, "_request", new=AsyncMock(return_value=mock_response.json.return_value)):
        result = await client.exchange_code_for_token(
            code="auth_code_123",
            client_id="app_id",
            client_secret="app_secret",
            redirect_uri="http://localhost:8000/callback",
        )

    assert result["access_token"] == "short_lived_token"
    # Token should be persisted
    assert oauth.is_token_valid("user_client") is True
    decrypted = oauth.get_access_token("user_client")
    assert decrypted == "short_lived_token"

    await client.close()


@pytest.mark.asyncio
async def test_threads_client_no_token_raises(db):
    oauth = OAuthService(db)
    client = ThreadsClient(oauth_service=oauth, user_id="user_no_token")

    with pytest.raises(ThreadsApiError) as exc:
        await client.get_current_user()
    assert exc.value.status_code == 401
    assert exc.value.is_permanent is True

    await client.close()


@pytest.mark.asyncio
async def test_threads_client_rate_limit_retry(db):
    oauth = OAuthService(db)
    oauth.save_token(user_id="user_rl", access_token="tok_rl", expires_in=3600)
    client = ThreadsClient(oauth_service=oauth, user_id="user_rl", max_retries=2)

    await client._get_client()  # ensure httpx client exists

    call_count = {"n": 0}

    # Mock httpx client.request to return 429 once, then 200
    async def flaky_request(method, url, *, params=None, json=None, **kwargs):
        call_count["n"] += 1
        response = AsyncMock()
        response.is_success = call_count["n"] > 1
        response.status_code = 429 if call_count["n"] == 1 else 200
        # httpx Response.json() is sync; return dict directly
        if call_count["n"] == 1:
            response.json = lambda: {
                "error": {"message": "Rate limited", "type": "OAuthException", "error_subcode": 1}
            }
        else:
            response.json = lambda: {"id": "123", "username": "testuser"}
        return response

    client._client.request = flaky_request

    result = await client.get_current_user()
    assert result["id"] == "123"
    assert call_count["n"] == 2  # retried once after 429

    await client.close()


# ------------------------------------------------------------------
# API route tests
# ------------------------------------------------------------------
def test_auth_status_endpoint(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/auth/threads/status")
        assert response.status_code == 200
        data = response.json()
        assert "connected" in data
        assert "permissions" in data
        # No access token should be exposed
        assert "access_token" not in str(data)
    finally:
        app.dependency_overrides.clear()


def test_auth_connect_endpoint(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/api/v1/auth/threads/connect")
        assert response.status_code == 200
        data = response.json()
        assert "authorization_url" in data
        assert "dialog/oauth" in data["authorization_url"]
        assert "state" in data
    finally:
        app.dependency_overrides.clear()


def test_auth_disconnect_endpoint(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.post("/api/v1/auth/threads/disconnect")
        assert response.status_code == 200
        data = response.json()
        assert "disconnected" in data
    finally:
        app.dependency_overrides.clear()


def test_health_endpoint(db):
    app.dependency_overrides[get_db_session] = lambda: db
    client = TestClient(app)
    try:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
    finally:
        app.dependency_overrides.clear()
