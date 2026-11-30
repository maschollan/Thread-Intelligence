"""Threads OAuth authentication routes.

Endpoints:
- GET /auth/threads/connect        -> start Meta OAuth flow
- GET /auth/threads/callback       -> OAuth callback, exchange code for token
- GET /auth/threads/status         -> token + permission status
- POST /auth/threads/disconnect    -> revoke token

Access tokens are NEVER returned to the frontend.
"""

import logging
import secrets
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.services.oauth_service import OAuthService
from app.services.gathering.threads_client import ThreadsClient
from app.core.config import settings

router = APIRouter(prefix="/auth/threads", tags=["Authentication"])

# OAuth scopes required for Threads integration
DEFAULT_SCOPE = "threads_keyword_search,threads_publish,threads_manage_comments,instagram_manage_messages"


def _get_oauth_service(db: Session = Depends(get_db_session)) -> OAuthService:
    return OAuthService(db)


@router.get("/connect")
async def threads_connect(
    oauth: OAuthService = Depends(_get_oauth_service),
) -> Dict[str, Any]:
    """Start the Meta OAuth authorization flow.

    Returns the authorization URL that the frontend should redirect the user to.
    """
    state = secrets.token_urlsafe(32)
    # In production, store `state` in a short-lived session/cache to verify on callback.
    auth_url = oauth.build_authorization_url(
        client_id=settings.THREADS_APP_ID,
        redirect_uri=settings.THREADS_REDIRECT_URI,
        scope=DEFAULT_SCOPE,
        state=state,
    )
    return {
        "authorization_url": auth_url,
        "state": state,
        "scope": DEFAULT_SCOPE,
    }


@router.get("/callback")
async def threads_callback(
    code: str = Query(..., description="Authorization code from Meta"),
    state: Optional[str] = Query(None, description="OAuth state parameter"),
    db: Session = Depends(get_db_session),
) -> Dict[str, Any]:
    """OAuth callback: exchange authorization code for access token.

    The frontend calls this after the user authorizes the app on Meta.
    """
    oauth = OAuthService(db)
    client = ThreadsClient(oauth_service=oauth, user_id="local_user")

    try:
        token_result = await client.exchange_code_for_token(
            code=code,
            client_id=settings.THREADS_APP_ID,
            client_secret=settings.THREADS_APP_SECRET,
            redirect_uri=settings.THREADS_REDIRECT_URI,
        )
    except Exception as exc:  # pragma: no cover - network / Meta errors
        logger = logging.getLogger("threads_intelligence.auth")
        logger.exception("OAuth callback failed")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Token exchange failed: {str(exc)}",
        )

    # Try to upgrade to long-lived token
    try:
        await client.exchange_for_long_lived_token(
            client_id=settings.THREADS_APP_ID,
            client_secret=settings.THREADS_APP_SECRET,
        )
    except Exception:  # pragma: no cover - long-lived upgrade is optional
        pass

    await client.close()

    # Check key permission
    has_keyword_perm = oauth.has_permission("threads_keyword_search")
    oauth.upsert_permission(
        permission_name="threads_keyword_search",
        granted=has_keyword_perm,
        status="GRANTED" if has_keyword_perm else "UNKNOWN",
        notes="Checked after OAuth callback",
    )

    return {
        "connected": True,
        "token_exchanged": True,
        "has_keyword_search_permission": has_keyword_perm,
        # NOTE: access_token is intentionally NOT returned
    }


@router.get("/status")
async def threads_auth_status(
    oauth: OAuthService = Depends(_get_oauth_service),
) -> Dict[str, Any]:
    """Return token and permission status (no token value exposed)."""
    token = oauth.get_token("local_user")
    token_valid = oauth.is_token_valid("local_user")

    permissions = oauth.get_all_permissions()
    perm_status = {
        p.permission_name: {
            "granted": p.granted,
            "status": p.status,
            "last_checked_at": p.last_checked_at.isoformat()
            if p.last_checked_at
            else None,
        }
        for p in permissions
    }

    return {
        "connected": token_valid,
        "token_expires_at": token.expires_at.isoformat() if token and token.expires_at else None,
        "permissions": perm_status,
    }


@router.post("/disconnect")
async def threads_disconnect(
    oauth: OAuthService = Depends(_get_oauth_service),
) -> Dict[str, Any]:
    """Revoke the stored access token."""
    revoked = oauth.revoke_token("local_user")
    return {"disconnected": revoked}
