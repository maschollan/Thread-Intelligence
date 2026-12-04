"""Scheduled refresh for the Threads long-lived access token."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from app.core.config import settings
from app.database.session import SessionLocal
from app.services.gathering.threads_client import ThreadsClient
from app.services.oauth_service import LOCAL_USER_ID, OAuthService

logger = logging.getLogger("threads_intelligence.token_refresh")

TOKEN_REFRESH_JOB_ID = "threads_token_refresh_job"


def refresh_threads_token_if_needed() -> Dict[str, Any]:
    """Refresh the token when it is close to expiry.

    Threads long-lived tokens last about 60 days and should be refreshed while
    still valid. Running this daily keeps the credential alive without user
    interaction.
    """
    db = SessionLocal()
    try:
        oauth = OAuthService(db)
        token = oauth.get_token(LOCAL_USER_ID)
        if not token or not token.is_valid:
            return {"status": "skipped", "reason": "no_token"}

        expires_at = token.expires_at
        if expires_at is None:
            return {"status": "skipped", "reason": "no_expiry"}
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        remaining = expires_at - datetime.now(timezone.utc)
        if remaining > timedelta(days=max(1, settings.THREADS_TOKEN_REFRESH_DAYS)):
            return {"status": "skipped", "reason": "not_due"}

        async def _run_refresh() -> Dict[str, Any]:
            client = ThreadsClient(oauth, LOCAL_USER_ID)
            try:
                return await client.refresh_access_token()
            finally:
                await client.close()

        result = asyncio.run(_run_refresh())
        refreshed = bool(result.get("access_token"))
        logger.info("Threads token refresh completed: refreshed=%s", refreshed)
        return {
            "status": "refreshed" if refreshed else "failed",
            "expires_in": result.get("expires_in"),
        }
    except Exception as exc:  # pragma: no cover - network / provider errors
        # Never log the token itself.
        logger.warning("Threads token refresh failed: %s", type(exc).__name__)
        return {"status": "failed", "error": type(exc).__name__}
    finally:
        db.close()


__all__ = ["TOKEN_REFRESH_JOB_ID", "refresh_threads_token_if_needed"]
