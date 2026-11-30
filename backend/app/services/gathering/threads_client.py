"""Threads Official API client.

Wraps Meta's official Threads API endpoints with:
- HTTPX client with timeout and retry (exponential backoff)
- Rate-limit detection and throttling
- Token validation
- Structured error logging
- Safe cancellation

Never stores or returns access tokens to the frontend.
"""

import logging
from typing import Any, Dict, Optional
from datetime import datetime, timezone

import httpx
from fastapi import HTTPException, status

from app.services.oauth_service import OAuthService
from app.core.config import settings

logger = logging.getLogger("threads_intelligence.threads_client")


class ThreadsApiError(Exception):
    """Raised when the Threads API returns an error response."""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        error_type: Optional[str] = None,
        error_subcode: Optional[int] = None,
        is_permanent: bool = False,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.error_type = error_type
        self.error_subcode = error_subcode
        self.is_permanent = is_permanent


class ThreadsClient:
    """Official Threads API client with resilience patterns."""

    # Threads API version — follows Meta Graph API versioning
    API_VERSION = "v19.0"
    BASE_URL = f"https://graph.facebook.com/{API_VERSION}"

    # Endpoints
    TOKEN_EXCHANGE_URL = f"{BASE_URL}/oauth/access_token"
    LONG_LIVED_TOKEN_URL = f"{BASE_URL}/oauth/access_token"
    USER_INFO_URL = f"{BASE_URL}/me"
    KEYWORD_SEARCH_URL = f"{BASE_URL}/threads/search"
    POST_DETAIL_URL_TEMPLATE = f"{BASE_URL}/{{post_id}}"
    REPLIES_URL_TEMPLATE = f"{BASE_URL}/{{post_id}}/replies"

    def __init__(
        self,
        oauth_service: OAuthService,
        user_id: str,
        timeout: float = 30.0,
        max_retries: int = 3,
    ):
        self.oauth = oauth_service
        self.user_id = user_id
        self.timeout = timeout
        self.max_retries = max_retries
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    # ------------------------------------------------------------------
    # Token helpers
    # ------------------------------------------------------------------
    async def _valid_access_token(self) -> str:
        token = self.oauth.get_access_token(self.user_id)
        if not token:
            raise ThreadsApiError(
                "No valid access token. User must authorize via OAuth.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                error_type="missing_token",
                is_permanent=True,
            )
        return token

    # ------------------------------------------------------------------
    # Request with retry + backoff
    # ------------------------------------------------------------------
    async def _request(
        self,
        method: str,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        client = await self._get_client()
        access_token = await self._valid_access_token()

        # Merge access token into params
        request_params = dict(params or {})
        request_params["access_token"] = access_token

        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                logger.debug(
                    "Threads API %s %s (attempt %d/%d)", method, url, attempt, self.max_retries
                )
                response = await client.request(
                    method, url, params=request_params, json=json
                )
                return await self._handle_response(response)

            except ThreadsApiError as exc:
                last_error = exc
                # Permanent errors (auth/permission) should not be retried
                if exc.is_permanent:
                    logger.warning(
                        "Permanent Threads API error: %s (type=%s)", exc, exc.error_type
                    )
                    raise
                # Rate-limit or server error -> retry with backoff
                if exc.status_code in (429, 500, 502, 503, 504):
                    backoff = min(2 ** attempt, 30)
                    logger.warning(
                        "Threads API throttled (%s). Retrying in %ds...",
                        exc.status_code,
                        backoff,
                    )
                    import asyncio

                    await asyncio.sleep(backoff)
                    continue
                raise

            except httpx.RequestError as exc:
                last_error = exc
                if attempt < self.max_retries:
                    backoff = min(2 ** attempt, 30)
                    logger.warning(
                        "Request error: %s. Retrying in %ds...", exc, backoff
                    )
                    import asyncio

                    await asyncio.sleep(backoff)
                    continue
                raise

        raise ThreadsApiError(
            f"Request failed after {self.max_retries} attempts: {last_error}",
            is_permanent=False,
        ) from last_error

    # ------------------------------------------------------------------
    # Response handling
    # ------------------------------------------------------------------
    async def _handle_response(self, response: httpx.Response) -> Dict[str, Any]:
        body: Dict[str, Any] = {}
        try:
            body = response.json()
        except Exception:  # pragma: no cover - non-JSON error body
            body = {"raw": response.text}

        if response.is_success:
            return body

        # Extract Meta error structure
        error = body.get("error", {}) if isinstance(body, dict) else {}
        error_type = error.get("type")
        error_message = error.get("message", f"HTTP {response.status_code}")
        error_subcode = error.get("error_subcode")

        # Map common Threads/Meta error conditions
        is_permanent = False
        if response.status_code == 401:
            is_permanent = True
            # Token may be expired — mark invalid
            token = self.oauth.get_token(self.user_id)
            if token:
                token.is_valid = False
                self.oauth.db.commit()
        elif response.status_code == 403:
            is_permanent = True  # permission denied
        elif response.status_code == 429:
            is_permanent = False  # rate limit -> retry
        elif response.status_code >= 500:
            is_permanent = False  # server error -> retry

        logger.error(
            "Threads API error %s: %s (type=%s, subcode=%s)",
            response.status_code,
            error_message,
            error_type,
            error_subcode,
        )

        raise ThreadsApiError(
            message=error_message,
            status_code=response.status_code,
            error_type=error_type,
            error_subcode=error_subcode,
            is_permanent=is_permanent,
        )

    # ------------------------------------------------------------------
    # OAuth token exchange
    # ------------------------------------------------------------------
    async def exchange_code_for_token(
        self,
        code: str,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
    ) -> Dict[str, Any]:
        """Exchange authorization code for short-lived access token."""
        params = {
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "code": code,
        }
        result = await self._request("POST", self.TOKEN_EXCHANGE_URL, params=params)

        # Persist token
        access_token = result.get("access_token")
        if access_token:
            self.oauth.save_token(
                user_id=self.user_id,
                access_token=access_token,
                token_type=result.get("token_type", "Bearer"),
                expires_in=result.get("expires_in"),
                scope=result.get("scope"),
            )
        return result

    async def exchange_for_long_lived_token(
        self,
        client_id: str,
        client_secret: str,
    ) -> Dict[str, Any]:
        """Exchange short-lived token for long-lived token (60 days)."""
        access_token = await self._valid_access_token()
        params = {
            "grant_type": "fb_exchange_token",
            "client_id": client_id,
            "client_secret": client_secret,
            "fb_exchange_token": access_token,
        }
        result = await self._request("POST", self.LONG_LIVED_TOKEN_URL, params=params)

        long_lived_token = result.get("access_token")
        if long_lived_token:
            self.oauth.save_token(
                user_id=self.user_id,
                access_token=long_lived_token,
                token_type=result.get("token_type", "Bearer"),
                expires_in=result.get("expires_in"),
            )
        return result

    async def validate_token(self) -> Dict[str, Any]:
        """Validate current access token via /me endpoint."""
        access_token = await self._valid_access_token()
        result = await self._request(
            "GET", self.USER_INFO_URL, params={"fields": "id,username,threads_profile"}
        )
        return result

    # ------------------------------------------------------------------
    # Threads data endpoints
    # ------------------------------------------------------------------
    async def get_current_user(self) -> Dict[str, Any]:
        """Get current authenticated user information."""
        return await self._request(
            "GET", self.USER_INFO_URL, params={"fields": "id,username"}
        )

    async def search_keyword(
        self,
        keyword: str,
        search_type: str = "RECENT",
        max_results: int = 25,
        since: Optional[str] = None,
        until: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Search Threads for a keyword (authorized public keyword search).

        Requires `threads_keyword_search` permission.
        """
        params: Dict[str, Any] = {
            "search_type": search_type,
            "q": keyword,
            "max_results": max_results,
        }
        if since:
            params["since"] = since
        if until:
            params["until"] = until
        return await self._request("GET", self.KEYWORD_SEARCH_URL, params=params)

    async def get_post(self, post_id: str) -> Dict[str, Any]:
        """Retrieve a single Threads post by ID."""
        url = self.POST_DETAIL_URL_TEMPLATE.format(post_id=post_id)
        return await self._request(
            "GET", url, params={"fields": "id,username,text,permalink,media_type,is_reply,like_count,reply_count,created_at"}
        )

    async def get_post_replies(
        self,
        post_id: str,
        max_results: int = 25,
    ) -> Dict[str, Any]:
        """Retrieve replies to a post (where authorized)."""
        url = self.REPLIES_URL_TEMPLATE.format(post_id=post_id)
        return await self._request(
            "GET",
            url,
            params={
                "fields": "id,username,text,permalink,media_type,is_reply,like_count,reply_count,created_at",
                "max_results": max_results,
            },
        )
