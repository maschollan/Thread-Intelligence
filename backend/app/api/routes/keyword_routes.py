"""Keyword routes (discovery, list, search)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.services.gathering.threads_client import (
    ThreadsAuthRequiredError,
    build_threads_client,
)
from app.services.keywords.keyword_service import KeywordDiscoveryService, DEFAULT_TOP_N
from app.services.keywords.search_expansion_service import (
    SearchExpansionService,
    SEARCH_STATUSES,
    DEFAULT_REQUEST_BUDGET,
    DEFAULT_MAX_POSTS_PER_KEYWORD,
    DEFAULT_THROTTLE_DELAY_SECONDS,
)
from app.models.post import Post
from app.models.keyword import Keyword
from app.models.search_job import SearchJob
from app.models.post_keyword import PostKeyword
from app.schemas.keyword import (
    KeywordDiscoveryRequest,
    KeywordDiscoveryResponse,
    KeywordResponse,
)

router = APIRouter(prefix="/keywords", tags=["Keywords"])


@router.post("/discover", response_model=KeywordDiscoveryResponse)
def discover_keywords(
    request: KeywordDiscoveryRequest,
    db: Session = Depends(get_db_session),
):
    """Discover top keywords from all gathered posts and replies."""
    # Gather all post and reply content. Prefer the original text and fall
    # back to cleaned_content so the same document is not counted twice.
    posts = db.query(Post).all()
    texts = []
    for post in posts:
        if post.content:
            texts.append(post.content)
        elif post.cleaned_content:
            texts.append(post.cleaned_content)

    # Also include replies
    from app.models.reply import Reply
    replies = db.query(Reply).all()
    for reply in replies:
        if reply.content:
            texts.append(reply.content)
        elif reply.cleaned_content:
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
    # Verify keyword exists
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
async def search_keyword(
    keyword_id: int,
    max_posts: int = Query(DEFAULT_MAX_POSTS_PER_KEYWORD, ge=1, le=100),
    db: Session = Depends(get_db_session),
):
    """Manually trigger search for a specific keyword (Phase 5).

    Creates a search job, runs the Threads API search, and collects posts.
    A failure for this keyword does NOT stop other keywords.
    """
    keyword = db.query(Keyword).filter(Keyword.id == keyword_id).first()
    if not keyword:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Keyword not found",
        )

    try:
        client = build_threads_client(db)
    except ThreadsAuthRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    service = SearchExpansionService(db)
    try:
        result = await service.search_keyword(
            keyword_id=keyword_id,
            max_posts=max_posts,
            client=client,
        )
        return result
    finally:
        await client.close()
        service.close()


@router.post("/search-all")
async def search_all_keywords(
    request_budget: int = Query(DEFAULT_REQUEST_BUDGET, ge=1, le=1000),
    max_posts_per_keyword: int = Query(DEFAULT_MAX_POSTS_PER_KEYWORD, ge=1, le=100),
    throttle_delay: float = Query(DEFAULT_THROTTLE_DELAY_SECONDS, ge=0, le=60),
    db: Session = Depends(get_db_session),
):
    """Search all available (unsearched) keywords in sequence.

    Respects request budget and throttling between requests.
    A failed keyword does NOT stop other keywords from being searched.
    """
    try:
        client = build_threads_client(db)
    except ThreadsAuthRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    service = SearchExpansionService(db)
    try:
        result = await service.search_all_keywords(
            request_budget=request_budget,
            max_posts_per_keyword=max_posts_per_keyword,
            throttle_delay=throttle_delay,
            client=client,
        )
        return result
    finally:
        await client.close()
        service.close()


@router.get("/search-jobs", response_model=list[dict])
def list_search_jobs(
    db: Session = Depends(get_db_session),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """List all search jobs with their status."""
    service = SearchExpansionService(db)
    try:
        jobs = service.get_all_search_jobs(limit=limit, offset=offset)
        return [
            {
                "id": j.id,
                "keyword_id": j.keyword_id,
                "status": j.status,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
                "total_results": j.total_results,
                "attempts": j.attempts,
                "error_message": j.error_message,
            }
            for j in jobs
        ]
    finally:
        service.close()


@router.get("/search-jobs/{job_id}", response_model=dict)
def get_search_job(
    job_id: int,
    db: Session = Depends(get_db_session),
):
    """Get a specific search job by ID."""
    service = SearchExpansionService(db)
    try:
        job = service.get_search_job(job_id)
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Search job not found",
            )
        return {
            "id": job.id,
            "keyword_id": job.keyword_id,
            "status": job.status,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            "total_results": job.total_results,
            "attempts": job.attempts,
            "error_message": job.error_message,
        }
    finally:
        service.close()


@router.get("/{keyword_id}/search-jobs", response_model=list[dict])
def get_keyword_search_jobs(
    keyword_id: int,
    db: Session = Depends(get_db_session),
):
    """Get all search jobs for a specific keyword."""
    # Verify keyword exists
    keyword = db.query(Keyword).filter(Keyword.id == keyword_id).first()
    if not keyword:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Keyword not found",
        )

    service = SearchExpansionService(db)
    try:
        jobs = service.get_search_jobs_for_keyword(keyword_id)
        return [
            {
                "id": j.id,
                "keyword_id": j.keyword_id,
                "status": j.status,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
                "total_results": j.total_results,
                "attempts": j.attempts,
                "error_message": j.error_message,
            }
            for j in jobs
        ]
    finally:
        service.close()
