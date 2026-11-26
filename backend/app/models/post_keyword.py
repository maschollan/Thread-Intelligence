"""Post-keyword association model."""

from typing import Optional
from sqlalchemy import ForeignKey, Float, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class PostKeyword(Base):
    __tablename__ = "post_keywords"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), nullable=False
    )
    keyword_id: Mapped[int] = mapped_column(
        ForeignKey("keywords.id", ondelete="CASCADE"), nullable=False
    )
    relevance_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    batch_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("keyword_batches.id", ondelete="SET NULL"), nullable=True
    )

    post: Mapped["Post"] = relationship("Post", back_populates="keywords")
    keyword: Mapped["Keyword"] = relationship("Keyword", back_populates="post_associations")
    batch: Mapped[Optional["KeywordBatch"]] = relationship(
        "KeywordBatch", back_populates="post_associations"
    )

    __table_args__ = (
        Index("ix_post_keywords_post_id", "post_id"),
        Index("ix_post_keywords_keyword_id", "keyword_id"),
        Index("ix_post_keywords_post_keyword", "post_id", "keyword_id", unique=True),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<PostKeyword(post_id={self.post_id}, keyword_id={self.keyword_id})>"
