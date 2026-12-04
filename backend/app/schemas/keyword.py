"""Pydantic schemas for keywords."""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict


class KeywordBase(BaseModel):
    keyword: str
    normalized_keyword: str
    frequency: Optional[int] = 0
    unique_post_count: int
    relevance_score: float
    search_status: str = "NOT_STARTED"
    historical_frequency: Optional[int] = 0


class KeywordCreate(KeywordBase):
    pass


class KeywordResponse(KeywordBase):
    id: Optional[int] = None
    first_detected: Optional[datetime] = None
    last_detected: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class KeywordDiscoveryRequest(BaseModel):
    top_n: int = 20
    batch_type: str = "discovery"


class KeywordDiscoveryResponse(BaseModel):
    keywords: List[KeywordResponse]
    batch_id: Optional[int] = None
    total_texts_analyzed: int
    message: str

    model_config = ConfigDict(from_attributes=True)


class KeywordBatchResponse(BaseModel):
    id: int
    batch_type: str
    status: str
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
