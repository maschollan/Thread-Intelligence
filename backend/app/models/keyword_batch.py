"""Keyword batch model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class KeywordBatch(Base):
    __tablename__ = "keyword_batches"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    batch_type: Mapped[str] = mapped_column(String(50), nullable=False, default="discovery")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="NOT_STARTED")
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    post_associations: Mapped[list["PostKeyword"]] = relationship(
        "PostKeyword", back_populates="batch", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<KeywordBatch(id={self.id}, batch_type={self.batch_type!r})>"
