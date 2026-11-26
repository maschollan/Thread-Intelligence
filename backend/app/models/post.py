"""Post model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, Text, DateTime, Boolean, Integer, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Post(Base):
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    external_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    source_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    cleaned_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    permalink: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    media_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    is_reply: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    likes_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    replies_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    source: Mapped[Optional["Source"]] = relationship("Source", back_populates="posts")
    replies: Mapped[list["Reply"]] = relationship(
        "Reply", foreign_keys="Reply.parent_post_id", back_populates="parent_post", cascade="all, delete-orphan"
    )
    keywords: Mapped[list["PostKeyword"]] = relationship(
        "PostKeyword", back_populates="post", cascade="all, delete-orphan"
    )
    locations: Mapped[list["PostLocation"]] = relationship(
        "PostLocation", back_populates="post", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_posts_created_at", "created_at"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Post(id={self.id}, external_id={self.external_id!r})>"
