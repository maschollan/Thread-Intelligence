"""Summary routes (rule-based, no LLM)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.services.summarization.summary_service import (
    SummaryService,
    SUMMARY_TYPES,
)
from app.schemas.summary import (
    SummaryGenerateRequest,
    SummaryGenerateResponse,
    SummaryResponse,
)

router = APIRouter(prefix="/summaries", tags=["Summaries"])


@router.post("/generate", response_model=SummaryGenerateResponse)
def generate_summary(
    request: SummaryGenerateRequest,
    db: Session = Depends(get_db_session),
):
    """Generate a rule-based summary using extractive NLP.

    No LLM, no Ollama, no external AI API.
    Uses TF-IDF sentence scoring and extractive summarization.
    """
    if request.summary_type not in SUMMARY_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid summary type: {request.summary_type}. "
                f"Must be one of {SUMMARY_TYPES}"
            ),
        )

    service = SummaryService(db)
    try:
        result = service.generate_summary(
            summary_type=request.summary_type,
            region_id=request.region_id,
            keyword_id=request.keyword_id,
            top_n=request.top_n,
            max_sentences=request.max_sentences,
            commit=True,
        )
        return result
    finally:
        service.close()


@router.get("/latest", response_model=Optional[SummaryResponse])
def get_latest_summary(
    db: Session = Depends(get_db_session),
    summary_type: Optional[str] = Query(
        None, description="Filter by summary type"
    ),
    region_id: Optional[int] = Query(
        None, description="Filter by region ID"
    ),
):
    """Get the latest summary from the database."""
    service = SummaryService(db)
    try:
        result = service.get_latest_summary(
            summary_type=summary_type, region_id=region_id
        )
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No summary found",
            )
        return result
    finally:
        service.close()


@router.get("/types")
def get_summary_types():
    """Get available summary types."""
    return {
        "summary_types": SUMMARY_TYPES,
        "descriptions": {
            "general": "General summary of most discussed topics",
            "top_five_trending": "Top five trending topics with volume and growth",
            "keyword": "Context of each top keyword using representative posts",
            "relationship": "Relationships between keywords based on co-occurrence",
            "regional": "Summarize discussions in a selected geographic area",
            "national": "Summarize overall national discussion patterns",
        },
        "note": "All summaries generated using rule-based extractive NLP. No LLM or external AI.",
    }
