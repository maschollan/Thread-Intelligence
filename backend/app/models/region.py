"""Region model."""

from typing import Optional

from sqlalchemy import String, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Region(Base):
    __tablename__ = "regions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    parent_region_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), nullable=True
    )
    region_type: Mapped[str] = mapped_column(String(50), nullable=False, default="city")

    parent: Mapped[Optional["Region"]] = relationship(
        "Region", remote_side=[id], back_populates="children"
    )
    children: Mapped[list["Region"]] = relationship("Region", back_populates="parent")
    post_locations: Mapped[list["PostLocation"]] = relationship(
        "PostLocation", back_populates="region", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_regions_name", "name"),
        Index("ix_regions_parent_region_id", "parent_region_id"),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Region(id={self.id}, name={self.name!r})>"
