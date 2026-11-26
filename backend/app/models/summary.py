"""Summary model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, Text, DateTime, ForeignKey, func, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Summary(Base):
    __tablename__ = "summaries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    summary_type: Mapped[str] = mapped_column(String(100), nullable=False)
    region_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), nullable=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_post_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    region: Mapped[Optional["Region"]] = relationship("Region")

    __table_args__ = (
        Index("ix_summaries_region_id", "region_id"),
        Index("ix_summaries_summary_type", "summary_type"),
        Index("ix_summaries_type_generated", "summary_type", "generated_at"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Summary(id={self.id}, type={self.summary_type!r})>"
