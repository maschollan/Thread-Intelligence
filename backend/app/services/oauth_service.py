"""Threads OAuth service — token management, state, and permissions."""

import base64
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.api_permission import ApiPermission
from app.models.oauth_state import OAuthState
from app.models.oauth_token import OAuthToken

logger = logging.getLogger("threads_intelligence.oauth")

LOCAL_USER_ID = "local_user"
THREADS_PLATFORM = "threads"

# Threads scopes required for this application. Publish/comment/message scopes
# are intentionally not requested: this is a read-only listening tool.
DEFAULT_SCOPES = ("threads_basic", "threads_keyword_search")
DEFAULT_SCOPE = ",".join(DEFAULT_SCOPES)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """SQLite may return naive datetimes; treat them as UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class OAuthService:
    """Handles Threads OAuth token storage, validation, and permission checks."""

    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------
    # Encryption helpers (token never stored in plain text)
    # ------------------------------------------------------------------
    def _get_cipher(self) -> Fernet:
        key = self._load_encryption_key()
        return Fernet(key)

    def _load_encryption_key(self) -> bytes:
        """Load the token encryption key, falling back to SECRET_KEY."""
        env_key = (settings.THREADS_OAUTH_ENCRYPTION_KEY or "").strip()
        if env_key:
            return env_key.encode()
        # Derive a stable key from the app SECRET_KEY so tokens remain
        # decryptable across restarts without an external secret store.
        derived = base64.urlsafe_b64encode(
            settings.SECRET_KEY.encode().ljust(32)[:32]
        )
        return derived

    def _encrypt(self, value: str) -> str:
        return self._get_cipher().encrypt(value.encode()).decode()

    def _decrypt(self, encrypted: str) -> str:
        return self._get_cipher().decrypt(encrypted.encode()).decode()

    # ------------------------------------------------------------------
    # Token CRUD
    # ------------------------------------------------------------------
    def save_token(
        self,
        user_id: str,
        access_token: str,
        token_type: str = "Bearer",
        expires_in: Optional[int] = None,
        refresh_token: Optional[str] = None,
        scope: Optional[str] = None,
        username: Optional[str] = None,
    ) -> OAuthToken:
        """Save or update an OAuth access token (encrypted at rest)."""
        expires_at: Optional[datetime] = None
        if expires_in is not None:
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

        existing = (
            self.db.query(OAuthToken)
            .filter_by(user_id=user_id, platform=THREADS_PLATFORM)
            .first()
        )
        if existing:
            existing.access_token_encrypted = self._encrypt(access_token)
            existing.token_type = token_type
            existing.expires_at = expires_at
            if refresh_token:
                existing.refresh_token_encrypted = self._encrypt(refresh_token)
            if scope:
                existing.scope = scope
            if username:
                existing.username = username
            existing.is_valid = True
            existing.updated_at = datetime.now(timezone.utc)
            token = existing
        else:
            token = OAuthToken(
                user_id=user_id,
                platform=THREADS_PLATFORM,
                username=username,
                access_token_encrypted=self._encrypt(access_token),
                token_type=token_type,
                expires_at=expires_at,
                refresh_token_encrypted=(
                    self._encrypt(refresh_token) if refresh_token else None
                ),
                scope=scope,
                is_valid=True,
            )
            self.db.add(token)

        self.db.commit()
        self.db.refresh(token)
        logger.info("OAuth token saved for user %s", user_id)
        return token

    def get_token(self, user_id: str) -> Optional[OAuthToken]:
        """Retrieve the stored (encrypted) OAuth token for a user."""
        return (
            self.db.query(OAuthToken)
            .filter_by(user_id=user_id, platform=THREADS_PLATFORM)
            .first()
        )

    def get_access_token(self, user_id: str) -> Optional[str]:
        """Return the decrypted access token, or None if not available."""
        token = self.get_token(user_id)
        if not token or not token.is_valid:
            return None
        expires_at = _as_utc(token.expires_at)
        if expires_at and expires_at <= datetime.now(timezone.utc):
            logger.warning("Access token expired for user %s", user_id)
            token.is_valid = False
            self.db.commit()
            return None
        return self._decrypt(token.access_token_encrypted)

    def is_token_valid(self, user_id: str) -> bool:
        """Check whether a valid, non-expired access token exists."""
        return self.get_access_token(user_id) is not None

    def update_token_metadata(
        self,
        user_id: str,
        username: Optional[str] = None,
        scope: Optional[str] = None,
    ) -> Optional[OAuthToken]:
        """Update non-secret token metadata (username/scopes)."""
        token = self.get_token(user_id)
        if not token:
            return None
        if username:
            token.username = username
        if scope:
            token.scope = scope
        token.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(token)
        return token

    def get_scopes(self, user_id: str) -> List[str]:
        """Return the scopes granted for a stored token."""
        token = self.get_token(user_id)
        if not token or not token.scope:
            return []
        return [part.strip() for part in token.scope.split(",") if part.strip()]

    def delete_token(self, user_id: str) -> bool:
        """Delete the local token record entirely."""
        token = self.get_token(user_id)
        if not token:
            return False
        self.db.delete(token)
        self.db.commit()
        logger.info("OAuth token deleted for user %s", user_id)
        return True

    def revoke_token(self, user_id: str) -> bool:
        """Revoke (invalidate) the stored token for a user."""
        token = self.get_token(user_id)
        if token:
            token.is_valid = False
            self.db.commit()
            logger.info("OAuth token revoked for user %s", user_id)
            return True
        return False

    # ------------------------------------------------------------------
    # Permission management
    # ------------------------------------------------------------------
    def upsert_permission(
        self,
        permission_name: str,
        granted: bool,
        status: str = "GRANTED",
        notes: Optional[str] = None,
    ) -> ApiPermission:
        """Record or update an API permission status."""
        perm = (
            self.db.query(ApiPermission)
            .filter_by(permission_name=permission_name)
            .first()
        )
        now = datetime.now(timezone.utc)
        if perm:
            perm.granted = granted
            perm.status = status
            perm.last_checked_at = now
            perm.notes = notes
        else:
            perm = ApiPermission(
                permission_name=permission_name,
                granted=granted,
                status=status,
                last_checked_at=now,
                notes=notes,
            )
            self.db.add(perm)
        self.db.commit()
        self.db.refresh(perm)
        return perm

    def get_permission(self, permission_name: str) -> Optional[ApiPermission]:
        return (
            self.db.query(ApiPermission)
            .filter_by(permission_name=permission_name)
            .first()
        )

    def has_permission(self, permission_name: str) -> bool:
        perm = self.get_permission(permission_name)
        return bool(perm and perm.granted and perm.status == "GRANTED")

    def get_all_permissions(self) -> List[ApiPermission]:
        return self.db.query(ApiPermission).all()

    # ------------------------------------------------------------------
    # OAuth state (CSRF / replay protection)
    # ------------------------------------------------------------------
    def create_state(self) -> str:
        """Create and persist a short-lived OAuth state value."""
        now = datetime.now(timezone.utc)
        ttl = max(60, int(settings.THREADS_OAUTH_STATE_TTL_SECONDS))
        cutoff = now - timedelta(seconds=ttl)

        # Best-effort cleanup of used or expired state rows.
        self.db.query(OAuthState).filter(
            OAuthState.used_at.isnot(None) | (OAuthState.created_at < cutoff)
        ).delete(synchronize_session=False)

        state = secrets.token_urlsafe(32)
        self.db.add(OAuthState(state=state, created_at=now))
        self.db.commit()
        return state

    def consume_state(self, state: str) -> bool:
        """Validate a state value once. Returns False if invalid/expired/used."""
        if not state:
            return False

        row = self.db.query(OAuthState).filter_by(state=state).first()
        if not row or row.used_at is not None:
            return False

        created_at = _as_utc(row.created_at)
        ttl = max(60, int(settings.THREADS_OAUTH_STATE_TTL_SECONDS))
        if created_at and datetime.now(timezone.utc) - created_at > timedelta(seconds=ttl):
            logger.warning("OAuth state expired.")
            return False

        row.used_at = datetime.now(timezone.utc)
        self.db.commit()
        return True

    # ------------------------------------------------------------------
    # OAuth flow helpers
    # ------------------------------------------------------------------
    def build_authorization_url(
        self,
        client_id: str,
        redirect_uri: str,
        scope: str = DEFAULT_SCOPE,
        state: Optional[str] = None,
        auth_base_url: Optional[str] = None,
    ) -> str:
        """Build the Threads OAuth authorization URL."""
        params: Dict[str, str] = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": scope,
            "response_type": "code",
        }
        if state:
            params["state"] = state
        base = auth_base_url or settings.THREADS_AUTH_BASE_URL
        return f"{base}?{urlencode(params)}"
