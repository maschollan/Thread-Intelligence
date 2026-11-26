"""Post explorer routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, or_

from app.api.dependencies import get_db_session
from app.models.post import Post
from app.models.source import Source
from app.schemas.post import PostResponse, PostListResponse

router = APIRouter(prefix="/posts", tags=["Posts"])


@router.get("", response_model=PostListResponse)
def list_posts(
    db: Session = Depends(get_db_session),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: Optional[str] = Query(None, description="Filter by keyword in content"),
    source_id: Optional[int] = Query(None, description="Filter by source ID"),
    is_reply: Optional[bool] = Query(None, description="Filter by reply flag"),
):
    """List posts with pagination and filtering."""
    query = db.query(Post).options(joinedload(Post.source))

    if keyword:
        query = query.filter(
            or_(Post.content.ilike(f"%{keyword}%"), Post.username.ilike(f"%{keyword}%"))
        )
    if source_id is not None:
        query = query.filter(Post.source_id == source_id)
    if is_reply is not None:
        query = query.filter(Post.is_reply == is_reply)

    total = query.count()
    offset = (page - 1) * page_size
    items = query.order_by(Post.collected_at.desc()).offset(offset).limit(page_size).all()

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{post_id}", response_model=PostResponse)
def get_post(post_id: int, db: Session = Depends(get_db_session)):
    """Get a single post by ID."""
    post = (
        db.query(Post)
        .options(joinedload(Post.source))
        .filter(Post.id == post_id)
        .first()
    )
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Post not found"
        )
    return post
