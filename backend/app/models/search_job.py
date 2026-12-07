"""Search job model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, func, Integer, Text, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class SearchJob(Base):
    __tablename__ = "search_jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    keyword_id: Mapped[int] = mapped_column(
        ForeignKey("keywords.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="NOT_STARTED")
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    total_results: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempts: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    keyword: Mapped["Keyword"] = relationship("Keyword")

    __table_args__ = (
        Index("ix_search_jobs_keyword_id", "keyword_id"),
        Index("ix_search_jobs_status", "status"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<SearchJob(id={self.id}, keyword_id={self.keyword_id})>"
