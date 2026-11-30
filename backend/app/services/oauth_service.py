"""Threads OAuth service — token management and permission validation."""

import base64
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any

from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from app.models.oauth_token import OAuthToken
from app.models.api_permission import ApiPermission
from app.core.config import settings

logger = logging.getLogger("threads_intelligence.oauth")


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
        """Load or generate encryption key for token at rest.

        In production this should come from a secure secret store.
        """
        env_key = os.environ.get("THREADS_OAUTH_ENCRYPTION_KEY")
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
    ) -> OAuthToken:
        """Save or update an OAuth access token (encrypted at rest)."""
        expires_at: Optional[datetime] = None
        if expires_in:
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

        existing = (
            self.db.query(OAuthToken)
            .filter_by(user_id=user_id, platform="threads")
            .first()
        )
        if existing:
            existing.access_token_encrypted = self._encrypt(access_token)
            existing.token_type = token_type
            existing.expires_at = expires_at
            if refresh_token:
                existing.refresh_token_encrypted = self._encrypt(refresh_token)
            existing.scope = scope
            existing.is_valid = True
            existing.updated_at = datetime.now(timezone.utc)
            token = existing
        else:
            token = OAuthToken(
                user_id=user_id,
                platform="threads",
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
            .filter_by(user_id=user_id, platform="threads")
            .first()
        )

    def get_access_token(self, user_id: str) -> Optional[str]:
        """Return the decrypted access token, or None if not available."""
        token = self.get_token(user_id)
        if not token or not token.is_valid:
            return None
        if token.expires_at:
            expires_at = token.expires_at
            # SQLite may store offset-naive datetimes; normalize to aware UTC
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at <= datetime.now(timezone.utc):
                logger.warning("Access token expired for user %s", user_id)
                token.is_valid = False
                self.db.commit()
                return None
        return self._decrypt(token.access_token_encrypted)

    def is_token_valid(self, user_id: str) -> bool:
        """Check whether a valid, non-expired access token exists."""
        return self.get_access_token(user_id) is not None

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

    def get_all_permissions(self) -> list[ApiPermission]:
        return self.db.query(ApiPermission).all()

    # ------------------------------------------------------------------
    # OAuth flow helpers
    # ------------------------------------------------------------------
    def build_authorization_url(
        self,
        client_id: str,
        redirect_uri: str,
        scope: str,
        state: str,
        auth_base_url: str = "https://www.facebook.com/v19.0/dialog/oauth",
    ) -> str:
        """Build the Meta OAuth authorization URL."""
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": scope,
            "state": state,
            "response_type": "code",
        }
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{auth_base_url}?{query}"

    def exchange_code_for_token(
        self,
        code: str,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        token_url: str = "https://graph.facebook.com/v19.0/oauth/access_token",
    ) -> Dict[str, Any]:
        """Exchange an authorization code for an access token.

        This is a placeholder skeleton — actual HTTP call is performed by
        ThreadsClient (see services/gathering/threads_client.py) so that
        HTTPX retry/backoff and rate-limit handling are centralized.
        """
        raise NotImplementedError(
            "Use ThreadsClient.exchange_code_for_token for the actual HTTP exchange."
        )
