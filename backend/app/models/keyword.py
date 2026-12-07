"""Keyword model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, func, Index, Integer, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Keyword(Base):
    __tablename__ = "keywords"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    keyword: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    normalized_keyword: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False
    )
    frequency: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=0)
    historical_frequency: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, default=0
    )
    relevance_score: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0.0"
    )
    search_status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="NOT_STARTED", server_default="NOT_STARTED"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    post_associations: Mapped[list["PostKeyword"]] = relationship(
        "PostKeyword", back_populates="keyword", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_keywords_search_status", "search_status"),
        Index("ix_keywords_relevance_score", "relevance_score"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Keyword(id={self.id}, keyword={self.keyword!r})>"
