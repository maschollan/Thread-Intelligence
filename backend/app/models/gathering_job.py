"""Gathering job model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, func, Integer, Text, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class GatheringJob(Base):
    __tablename__ = "gathering_jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_type: Mapped[str] = mapped_column(String(50), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="PENDING")
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    total_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_collected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_duplicates: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_gathering_jobs_status", "status"),
        Index("ix_gathering_jobs_started_at", "started_at"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<GatheringJob(id={self.id}, status={self.status!r})>"
