"""Keyword relationship model."""

from datetime import datetime
from typing import Optional
from sqlalchemy import ForeignKey, Float, DateTime, func, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class KeywordRelationship(Base):
    __tablename__ = "keyword_relationships"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    keyword_a_id: Mapped[int] = mapped_column(
        ForeignKey("keywords.id", ondelete="CASCADE"), nullable=False
    )
    keyword_b_id: Mapped[int] = mapped_column(
        ForeignKey("keywords.id", ondelete="CASCADE"), nullable=False
    )
    cooccurrence_count: Mapped[int] = mapped_column(default=0, nullable=False)
    jaccard_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    relationship_strength: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    keyword_a: Mapped["Keyword"] = relationship(
        "Keyword", foreign_keys=[keyword_a_id]
    )
    keyword_b: Mapped["Keyword"] = relationship(
        "Keyword", foreign_keys=[keyword_b_id]
    )

    __table_args__ = (
        UniqueConstraint("keyword_a_id", "keyword_b_id", name="uq_keyword_pair"),
        Index("ix_keyword_relationships_pair", "keyword_a_id", "keyword_b_id"),
        Index("ix_keyword_relationships_strength", "relationship_strength"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<KeywordRelationship(a={self.keyword_a_id}, b={self.keyword_b_id})>"
        )
