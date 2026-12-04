"""Threads OAuth authentication routes.

Endpoints:
- GET /auth/threads/connect        -> start Threads OAuth flow
- GET /auth/threads/callback       -> OAuth callback, exchange code for token
- GET /auth/threads/status         -> token + permission status
- POST /auth/threads/disconnect    -> remove the local token

Access tokens are NEVER returned to the frontend.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.config import settings
from app.services.gathering.threads_client import ThreadsApiError, ThreadsClient
from app.services.oauth_service import DEFAULT_SCOPE, LOCAL_USER_ID, OAuthService

logger = logging.getLogger("threads_intelligence.auth")

router = APIRouter(prefix="/auth/threads", tags=["Authentication"])

KEYWORD_SEARCH_SCOPE = "threads_keyword_search"


def _get_oauth_service(db: Session = Depends(get_db_session)) -> OAuthService:
    return OAuthService(db)


def _callback_redirect(**params: str) -> RedirectResponse:
    """Redirect the browser back to the frontend after the OAuth callback."""
    base = settings.FRONTEND_URL.rstrip("/")
    query = urlencode({k: v for k, v in params.items() if v is not None})
    return RedirectResponse(f"{base}/gathering?{query}", status_code=302)


def _credentials_configured() -> bool:
    return bool(settings.THREADS_APP_ID and settings.THREADS_APP_SECRET)


def _iso_utc(value: Optional[datetime]) -> Optional[str]:
    """Serialize a (possibly naive) SQLite datetime as explicit UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


@router.get("/connect")
async def threads_connect(
    oauth: OAuthService = Depends(_get_oauth_service),
) -> Dict[str, Any]:
    """Start the Threads OAuth authorization flow.

    Returns the authorization URL that the frontend should redirect the user to.
    """
    if not _credentials_configured():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "THREADS_APP_ID dan THREADS_APP_SECRET belum diisi di backend/.env. "
                "Isi kredensial tersebut lalu restart backend."
            ),
        )

    state = oauth.create_state()
    auth_url = oauth.build_authorization_url(
        client_id=settings.THREADS_APP_ID,
        redirect_uri=settings.THREADS_REDIRECT_URI,
        scope=DEFAULT_SCOPE,
        state=state,
    )
    return {
        "auth_url": auth_url,
        "authorization_url": auth_url,
        "state": state,
        "scope": DEFAULT_SCOPE,
    }


@router.get("/callback")
async def threads_callback(
    code: Optional[str] = Query(None, description="Authorization code from Threads"),
    state: Optional[str] = Query(None, description="OAuth state parameter"),
    error: Optional[str] = Query(None, description="Error returned by Threads"),
    error_description: Optional[str] = Query(None),
    db: Session = Depends(get_db_session),
) -> RedirectResponse:
    """OAuth callback: validate state, exchange code, and store the token."""
    oauth = OAuthService(db)

    if error:
        logger.warning("Threads OAuth denied by user: %s", error)
        return _callback_redirect(oauth_error="access_denied")

    if not oauth.consume_state(state or ""):
        logger.warning("Threads OAuth callback rejected: invalid or used state.")
        return _callback_redirect(oauth_error="state_invalid")

    if not code:
        return _callback_redirect(oauth_error="missing_code")

    if not _credentials_configured():
        return _callback_redirect(oauth_error="not_configured")

    client = ThreadsClient(oauth_service=oauth, user_id=LOCAL_USER_ID)
    username: Optional[str] = None
    try:
        await client.exchange_code_for_token(
            code=code,
            client_id=settings.THREADS_APP_ID,
            client_secret=settings.THREADS_APP_SECRET,
            redirect_uri=settings.THREADS_REDIRECT_URI,
        )

        # Long-lived token upgrade is optional; the short-lived token still works.
        try:
            await client.exchange_for_long_lived_token(
                client_id=settings.THREADS_APP_ID,
                client_secret=settings.THREADS_APP_SECRET,
            )
        except ThreadsApiError as exc:
            logger.warning(
                "Long-lived token exchange failed: status=%s type=%s",
                exc.status_code,
                exc.error_type,
            )

        # Username is useful in the UI but not required for a successful connect.
        try:
            user = await client.get_current_user()
            username = user.get("username")
            if username:
                oauth.update_token_metadata(LOCAL_USER_ID, username=username)
        except ThreadsApiError as exc:
            logger.warning(
                "Unable to read Threads profile: status=%s type=%s",
                exc.status_code,
                exc.error_type,
            )

    except ThreadsApiError as exc:
        logger.warning(
            "OAuth token exchange failed: status=%s type=%s",
            exc.status_code,
            exc.error_type,
        )
        return _callback_redirect(oauth_error="token_exchange_failed")
    except Exception:
        logger.exception("Unexpected OAuth callback failure.")
        return _callback_redirect(oauth_error="token_exchange_failed")
    finally:
        await client.close()

    scopes = oauth.get_scopes(LOCAL_USER_ID)
    keyword_granted = KEYWORD_SEARCH_SCOPE in scopes
    oauth.upsert_permission(
        permission_name=KEYWORD_SEARCH_SCOPE,
        granted=keyword_granted,
        status="GRANTED" if keyword_granted else "DENIED",
        notes=f"Scopes from token: {','.join(scopes) or 'unknown'}",
    )

    return _callback_redirect(
        connected="1",
        username=username or "",
        keyword_search="1" if keyword_granted else "0",
    )


@router.get("/status")
async def threads_auth_status(
    oauth: OAuthService = Depends(_get_oauth_service),
) -> Dict[str, Any]:
    """Return token and permission status (no token value exposed)."""
    token = oauth.get_token(LOCAL_USER_ID)
    token_valid = oauth.get_access_token(LOCAL_USER_ID) is not None
    scopes = oauth.get_scopes(LOCAL_USER_ID) if token else []
    keyword_granted = KEYWORD_SEARCH_SCOPE in scopes

    permissions = oauth.get_all_permissions()
    perm_status = {
        p.permission_name: {
            "granted": p.granted,
            "status": p.status,
            "last_checked_at": _iso_utc(p.last_checked_at),
        }
        for p in permissions
    }

    expires_at = _iso_utc(token.expires_at) if token else None

    return {
        "connected": token_valid,
        "username": token.username if token else None,
        "expires_at": expires_at,
        # Kept for older frontend clients.
        "token_expires_at": expires_at,
        "scopes": scopes,
        "keyword_search_granted": keyword_granted,
        "permissions": perm_status,
    }


@router.post("/disconnect")
async def threads_disconnect(
    oauth: OAuthService = Depends(_get_oauth_service),
) -> Dict[str, Any]:
    """Remove the local token and mark the permission as revoked."""
    deleted = oauth.delete_token(LOCAL_USER_ID)
    oauth.upsert_permission(
        permission_name=KEYWORD_SEARCH_SCOPE,
        granted=False,
        status="REVOKED",
        notes="Disconnected from the Settings/Gathering UI",
    )
    return {"disconnected": deleted, "connected": False}
