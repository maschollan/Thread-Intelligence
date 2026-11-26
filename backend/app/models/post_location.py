"""Post location model."""

from typing import Optional
from sqlalchemy import ForeignKey, Float, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class PostLocation(Base):
    __tablename__ = "post_locations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), nullable=False
    )
    region_id: Mapped[int] = mapped_column(
        ForeignKey("regions.id", ondelete="CASCADE"), nullable=False
    )
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    detection_method: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    post: Mapped["Post"] = relationship("Post", back_populates="locations")
    region: Mapped["Region"] = relationship("Region", back_populates="post_locations")

    __table_args__ = (
        Index("ix_post_locations_post_id", "post_id"),
        Index("ix_post_locations_region_id", "region_id"),
        Index("ix_post_locations_post_region", "post_id", "region_id"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<PostLocation(post_id={self.post_id}, region_id={self.region_id})>"
