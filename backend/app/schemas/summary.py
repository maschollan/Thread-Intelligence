"""Pydantic schemas for summarization."""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict


class SummaryBase(BaseModel):
    summary_type: str
    region_id: Optional[int] = None
    keyword_id: Optional[int] = None
    content: str
    source_post_ids: List[int] = []


class SummaryCreate(SummaryBase):
    pass


class SummaryResponse(SummaryBase):
    id: int
    generated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class SummaryGenerateRequest(BaseModel):
    summary_type: str
    region_id: Optional[int] = None
    keyword_id: Optional[int] = None
    top_n: int = 5
    max_sentences: int = 5


class SummaryGenerateResponse(BaseModel):
    summary_type: str
    region_id: Optional[int] = None
    keyword_id: Optional[int] = None
    content: str
    source_post_ids: List[int] = []
    generated_at: Optional[datetime] = None
    message: str
    sentence_count: int
    total_posts_analyzed: int

    model_config = ConfigDict(from_attributes=True)
