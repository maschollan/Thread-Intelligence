"""Dashboard routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.api.dependencies import get_db_session
from app.models.post import Post
from app.models.reply import Reply
from app.models.keyword import Keyword
from app.models.gathering_job import GatheringJob

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard/overview")
def dashboard_overview(db: Session = Depends(get_db_session)):
    """Return overview statistics for the dashboard."""
    total_posts = db.query(func.count(Post.id)).scalar() or 0
    total_replies = db.query(func.count(Reply.id)).scalar() or 0
    unique_keywords = db.query(func.count(Keyword.id)).scalar() or 0
    gathering_sessions = db.query(func.count(GatheringJob.id)).scalar() or 0

    last_job = (
        db.query(GatheringJob)
        .order_by(GatheringJob.started_at.desc())
        .first()
    )
    last_gathering = last_job.started_at.isoformat() if last_job and last_job.started_at else None

    return {
        "total_posts": total_posts,
        "total_replies": total_replies,
        "unique_keywords": unique_keywords,
        "gathering_sessions": gathering_sessions,
        "last_gathering": last_gathering,
        "automation_status": "inactive",
    }
