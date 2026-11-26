"""Trend snapshot model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import ForeignKey, Integer, Float, DateTime, func, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class TrendSnapshot(Base):
    __tablename__ = "trend_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    keyword_id: Mapped[int] = mapped_column(
        ForeignKey("keywords.id", ondelete="CASCADE"), nullable=False
    )
    region_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), nullable=True
    )
    post_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reply_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    engagement_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    growth_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    keyword: Mapped["Keyword"] = relationship("Keyword")
    region: Mapped[Optional["Region"]] = relationship("Region")

    __table_args__ = (
        Index("ix_trend_snapshots_keyword_captured", "keyword_id", "captured_at"),
        Index("ix_trend_snapshots_region_id", "region_id"),
        Index("ix_trend_snapshots_captured_at", "captured_at"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TrendSnapshot(id={self.id}, keyword_id={self.keyword_id})>"
