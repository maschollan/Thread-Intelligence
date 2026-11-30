"""Keyword routes (discovery, list, search)."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.services.keywords.keyword_service import KeywordDiscoveryService, DEFAULT_TOP_N
from app.models.post import Post
from app.schemas.keyword import (
    KeywordDiscoveryRequest,
    KeywordDiscoveryResponse,
    KeywordResponse,
    KeywordBatchResponse,
)

router = APIRouter(prefix="/keywords", tags=["Keywords"])


@router.post("/discover", response_model=KeywordDiscoveryResponse)
def discover_keywords(
    request: KeywordDiscoveryRequest,
    db: Session = Depends(get_db_session),
):
    """Discover top keywords from all gathered posts and replies."""
    # Gather all post and reply content
    posts = db.query(Post).all()
    texts = []
    for post in posts:
        if post.content:
            texts.append(post.content)
        if post.cleaned_content:
            texts.append(post.cleaned_content)

    # Also include replies
    from app.models.reply import Reply
    replies = db.query(Reply).all()
    for reply in replies:
        if reply.content:
            texts.append(reply.content)
        if reply.cleaned_content:
            texts.append(reply.cleaned_content)

    service = KeywordDiscoveryService(db)
    try:
        result = service.discover_keywords(
            texts=texts,
            top_n=request.top_n,
            batch_type=request.batch_type,
            commit=True,
        )
        return result
    finally:
        service.close()


@router.get("", response_model=list[KeywordResponse])
def list_keywords(
    db: Session = Depends(get_db_session),
    limit: int = Query(DEFAULT_TOP_N, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List discovered keywords from the database."""
    service = KeywordDiscoveryService(db)
    try:
        return service.get_keywords_from_db(limit=limit, offset=offset)
    finally:
        service.close()


@router.get("/{keyword_id}/posts")
def get_keyword_posts(
    keyword_id: int,
    db: Session = Depends(get_db_session),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """Get posts associated with a keyword."""
    from app.models.post_keyword import PostKeyword

    # Verify keyword exists
    from app.models.keyword import Keyword
    keyword = db.query(Keyword).filter(Keyword.id == keyword_id).first()
    if not keyword:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Keyword not found",
        )

    # Get associated post IDs
    associations = (
        db.query(PostKeyword)
        .filter(PostKeyword.keyword_id == keyword_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    post_ids = [a.post_id for a in associations]
    posts = db.query(Post).filter(Post.id.in_(post_ids)).all() if post_ids else []

    return {
        "keyword_id": keyword_id,
        "keyword": keyword.keyword,
        "total": len(associations),
        "page": page,
        "page_size": page_size,
        "posts": [
            {
                "id": p.id,
                "external_id": p.external_id,
                "username": p.username,
                "content": p.content,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in posts
        ],
    }


@router.post("/{keyword_id}/search")
def search_keyword(
    keyword_id: int,
    db: Session = Depends(get_db_session),
):
    """Manually trigger search for a specific keyword (Phase 5 placeholder)."""
    from app.models.keyword import Keyword
    from app.models.search_job import SearchJob

    keyword = db.query(Keyword).filter(Keyword.id == keyword_id).first()
    if not keyword:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Keyword not found",
        )

    # Create a search job record (Phase 5 will implement actual API search)
    job = SearchJob(
        keyword_id=keyword_id,
        status="NOT_STARTED",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    return {
        "keyword_id": keyword_id,
        "keyword": keyword.keyword,
        "search_job_id": job.id,
        "status": job.status,
        "message": "Search job created. Actual Threads API search implemented in Phase 5.",
    }
