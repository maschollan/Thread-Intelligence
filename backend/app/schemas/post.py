"""Pydantic schemas for posts."""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict


class PostBase(BaseModel):
    external_id: str
    source_id: Optional[int] = None
    username: Optional[str] = None
    content: str
    cleaned_content: Optional[str] = None
    permalink: Optional[str] = None
    media_type: Optional[str] = None
    is_reply: bool = False
    created_at: Optional[datetime] = None
    likes_count: Optional[int] = None
    replies_count: Optional[int] = None


class PostCreate(PostBase):
    pass


class PostResponse(PostBase):
    id: int
    collected_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PostListResponse(BaseModel):
    items: List[PostResponse]
    total: int
    page: int
    page_size: int

    model_config = ConfigDict(from_attributes=True)
