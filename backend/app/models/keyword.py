"""Keyword model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, func, Index, Integer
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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    post_associations: Mapped[list["PostKeyword"]] = relationship(
        "PostKeyword", back_populates="keyword", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Keyword(id={self.id}, keyword={self.keyword!r})>"
