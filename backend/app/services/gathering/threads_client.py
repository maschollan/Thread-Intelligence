"""Threads Official API client.

Wraps Meta's official Threads API endpoints with:
- HTTPX client with timeout and retry (exponential backoff)
- Rate-limit handling (including Retry-After)
- Token validation and refresh
- Key pagination for keyword search
- Structured error logging without exposing tokens

Never stores or returns access tokens to the frontend.
"""

import asyncio
import logging
from typing import Any, Dict, Optional

import httpx
from fastapi import status

from app.services.oauth_service import LOCAL_USER_ID, OAuthService

logger = logging.getLogger("threads_intelligence.threads_client")

# Fields requested for post/search results.
POST_FIELDS = (
    "id,username,text,permalink,media_type,is_reply,like_count,"
    "reply_count,created_at"
)

# Threads keyword search supports TOP and RECENT.
SEARCH_TYPES = ("TOP", "RECENT")


class ThreadsApiError(Exception):
    """Raised when the Threads API returns an error response."""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        error_type: Optional[str] = None,
        error_subcode: Optional[int] = None,
        is_permanent: bool = False,
        retry_after: Optional[float] = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.error_type = error_type
        self.error_subcode = error_subcode
        self.is_permanent = is_permanent
        self.retry_after = retry_after


class ThreadsAuthRequiredError(RuntimeError):
    """Raised when an operation needs a valid Threads OAuth token."""


def build_threads_client(db) -> "ThreadsClient":
    """Create a client for the locally connected Threads account.

    Raises:
        ThreadsAuthRequiredError: when no valid token is stored.
    """
    oauth = OAuthService(db)
    if not oauth.is_token_valid(LOCAL_USER_ID):
        raise ThreadsAuthRequiredError("Hubungkan akun Threads terlebih dahulu.")
    return ThreadsClient(oauth, LOCAL_USER_ID)


class ThreadsClient:
    """Official Threads API client with resilience patterns."""

    # Threads API base (graph.threads.net, NOT graph.facebook.com).
    API_VERSION = "v1.0"
    BASE_URL = f"https://graph.threads.net/{API_VERSION}"

    # OAuth endpoints.
    TOKEN_EXCHANGE_URL = "https://graph.threads.net/oauth/access_token"
    LONG_LIVED_TOKEN_URL = "https://graph.threads.net/access_token"
    REFRESH_TOKEN_URL = "https://graph.threads.net/refresh_access_token"

    # Data endpoints.
    USER_INFO_URL = f"{BASE_URL}/me"
    KEYWORD_SEARCH_URL = f"{BASE_URL}/keyword_search"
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
        *,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
        authorized: bool = True,
    ) -> Dict[str, Any]:
        client = await self._get_client()
        request_params = dict(params or {})

        if authorized:
            request_params["access_token"] = await self._valid_access_token()

        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                logger.debug(
                    "Threads API %s %s (attempt %d/%d)",
                    method,
                    url,
                    attempt,
                    self.max_retries,
                )
                response = await client.request(
                    method,
                    url,
                    params=request_params,
                    data=data,
                    json=json,
                )
                return await self._handle_response(response, authorized=authorized)

            except ThreadsApiError as exc:
                last_error = exc
                if exc.is_permanent:
                    logger.warning(
                        "Permanent Threads API error: %s (type=%s)",
                        exc,
                        exc.error_type,
                    )
                    raise

                if exc.status_code in (429, 500, 502, 503, 504):
                    backoff = exc.retry_after or min(2 ** attempt, 30)
                    logger.warning(
                        "Threads API throttled (%s). Retrying in %.1fs...",
                        exc.status_code,
                        backoff,
                    )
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
    async def _handle_response(
        self, response: httpx.Response, authorized: bool = True
    ) -> Dict[str, Any]:
        body: Dict[str, Any] = {}
        try:
            parsed = response.json()
            if isinstance(parsed, dict):
                body = parsed
            else:
                body = {"data": parsed}
        except Exception:  # pragma: no cover - non-JSON error body
            body = {"raw": response.text}

        if response.is_success:
            return body

        error = body.get("error", {}) if isinstance(body, dict) else {}
        error_type = error.get("type")
        error_message = error.get("message", f"HTTP {response.status_code}")
        error_subcode = error.get("error_subcode")

        retry_after: Optional[float] = None
        if response.status_code == 429:
            raw_retry_after = response.headers.get("Retry-After")
            if raw_retry_after:
                try:
                    retry_after = float(raw_retry_after)
                except ValueError:
                    retry_after = None

        is_permanent = False
        if response.status_code == 401:
            is_permanent = True
            if authorized:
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
            retry_after=retry_after,
        )

    # ------------------------------------------------------------------
    # OAuth token exchange / refresh
    # ------------------------------------------------------------------
    async def exchange_code_for_token(
        self,
        code: str,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
    ) -> Dict[str, Any]:
        """Exchange an authorization code for a short-lived access token."""
        form = {
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
            "code": code,
        }
        result = await self._request(
            "POST", self.TOKEN_EXCHANGE_URL, data=form, authorized=False
        )

        access_token = result.get("access_token")
        if not access_token:
            raise ThreadsApiError(
                "Token exchange did not return an access token.",
                status_code=status.HTTP_400_BAD_REQUEST,
                is_permanent=True,
            )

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
        client_id: str = "",
        client_secret: str = "",
    ) -> Dict[str, Any]:
        """Exchange the current short-lived token for a long-lived token."""
        access_token = await self._valid_access_token()
        params = {
            "grant_type": "th_exchange_token",
            "client_secret": client_secret,
            "access_token": access_token,
        }
        result = await self._request(
            "GET", self.LONG_LIVED_TOKEN_URL, params=params, authorized=False
        )

        long_lived_token = result.get("access_token")
        if long_lived_token:
            self.oauth.save_token(
                user_id=self.user_id,
                access_token=long_lived_token,
                token_type=result.get("token_type", "Bearer"),
                expires_in=result.get("expires_in"),
                scope=result.get("scope"),
            )
        return result

    async def refresh_access_token(self) -> Dict[str, Any]:
        """Refresh a long-lived token before it expires."""
        access_token = await self._valid_access_token()
        params = {
            "grant_type": "th_refresh_token",
            "access_token": access_token,
        }
        result = await self._request(
            "GET", self.REFRESH_TOKEN_URL, params=params, authorized=False
        )

        new_token = result.get("access_token")
        if new_token:
            self.oauth.save_token(
                user_id=self.user_id,
                access_token=new_token,
                token_type=result.get("token_type", "Bearer"),
                expires_in=result.get("expires_in"),
                scope=result.get("scope"),
            )
        return result

    async def validate_token(self) -> Dict[str, Any]:
        """Validate the current access token via the /me endpoint."""
        result = await self.get_current_user()
        self.oauth.update_token_metadata(
            self.user_id, username=result.get("username")
        )
        return result

    # ------------------------------------------------------------------
    # Threads data endpoints
    # ------------------------------------------------------------------
    async def get_current_user(self) -> Dict[str, Any]:
        """Get the current authenticated user's id and username."""
        return await self._request(
            "GET", self.USER_INFO_URL, params={"fields": "id,username"}
        )

    async def search_keyword(
        self,
        keyword: str,
        search_type: str = "RECENT",
        max_results: int = 25,
    ) -> Dict[str, Any]:
        """Search Threads for a keyword with cursor pagination.

        Requires the ``threads_keyword_search`` permission.
        """
        normalized_type = (search_type or "RECENT").upper()
        if normalized_type not in SEARCH_TYPES:
            raise ValueError(
                f"search_type harus salah satu dari {SEARCH_TYPES}, bukan {search_type!r}"
            )

        remaining = max(0, int(max_results))
        if remaining == 0:
            return {"data": [], "paging": {}}

        collected: list[Dict[str, Any]] = []
        after: Optional[str] = None
        seen_cursors: set[str] = set()
        last_paging: Dict[str, Any] = {}

        while len(collected) < remaining:
            page_size = min(remaining - len(collected), 100)
            params: Dict[str, Any] = {
                "q": keyword,
                "search_type": normalized_type,
                "fields": POST_FIELDS,
                "limit": page_size,
            }
            if after:
                params["after"] = after

            result = await self._request("GET", self.KEYWORD_SEARCH_URL, params=params)
            page_data = result.get("data") or []
            if not isinstance(page_data, list):
                page_data = []
            collected.extend(page_data)

            last_paging = result.get("paging") or {}
            after = (last_paging.get("cursors") or {}).get("after")
            if not after or not page_data or after in seen_cursors:
                break
            seen_cursors.add(after)

        return {"data": collected[:remaining], "paging": last_paging}

    async def get_post(self, post_id: str) -> Dict[str, Any]:
        """Retrieve a single Threads post by ID."""
        url = self.POST_DETAIL_URL_TEMPLATE.format(post_id=post_id)
        return await self._request(
            "GET", url, params={"fields": POST_FIELDS}
        )

    async def get_post_replies(
        self,
        post_id: str,
        max_results: int = 25,
    ) -> Dict[str, Any]:
        """Retrieve replies to a post (where authorized)."""
        url = self.REPLIES_URL_TEMPLATE.format(post_id=post_id)
        limit = max(1, min(int(max_results), 100))
        return await self._request(
            "GET",
            url,
            params={"fields": POST_FIELDS, "limit": limit},
        )
