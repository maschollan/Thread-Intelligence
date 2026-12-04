"""Threads OAuth token model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, Integer, Boolean, func, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class OAuthToken(Base):
    __tablename__ = "oauth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(50), nullable=False, default="threads")
    username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    access_token_encrypted: Mapped[str] = mapped_column(String(1024), nullable=False)
    token_type: Mapped[str] = mapped_column(String(50), nullable=False, default="Bearer")
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    refresh_token_encrypted: Mapped[Optional[str]] = mapped_column(
        String(1024), nullable=True
    )
    scope: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_oauth_tokens_user_platform", "user_id", "platform", unique=True),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<OAuthToken(id={self.id}, user_id={self.user_id!r})>"
