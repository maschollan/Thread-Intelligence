"""Keyword search expansion service (PLAN.md section 8).

For every discovered keyword:
1. Create a search job.
2. Submit an authorized API request (via ThreadsClient).
3. Collect matching posts.
4. Collect accessible replies.
5. Record the originating keyword.
6. Normalize incoming data.
7. Deduplicate.
8. Update keyword associations.
9. Update search statistics.

Each keyword must have an independent search status:
NOT_STARTED, QUEUED, RUNNING, COMPLETED, PARTIAL, FAILED.

A failed keyword search must not stop other keyword searches.
Configurable request budgets and throttling.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.services.keywords.keyword_service import KeywordDiscoveryService
from app.services.gathering.threads_client import ThreadsClient, ThreadsApiError
from app.models.keyword import Keyword
from app.models.search_job import SearchJob
from app.models.post import Post
from app.models.source import Source
from app.models.post_keyword import PostKeyword
from app.database.session import SessionLocal

logger = logging.getLogger("threads_intelligence.search_expansion")

# Supported search statuses (PLAN.md section 8)
SEARCH_STATUSES = ["NOT_STARTED", "QUEUED", "RUNNING", "COMPLETED", "PARTIAL", "FAILED"]

# Default request budget per search-all operation
DEFAULT_REQUEST_BUDGET = 100
DEFAULT_MAX_POSTS_PER_KEYWORD = 25
DEFAULT_THROTTLE_DELAY_SECONDS = 1.0


class SearchExpansionService:
    """Manages keyword search expansion with queue, status tracking, and throttling."""

    def __init__(self, db: Optional[SessionLocal] = None):
        self.db = db or SessionLocal()

    # ------------------------------------------------------------------
    # Search job management
    # ------------------------------------------------------------------
    def create_search_job(
        self,
        keyword_id: int,
        status: str = "NOT_STARTED",
    ) -> SearchJob:
        """Create a new search job for a keyword."""
        if status not in SEARCH_STATUSES:
            raise ValueError(f"Invalid status: {status}. Must be one of {SEARCH_STATUSES}")

        job = SearchJob(keyword_id=keyword_id, status=status)
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        logger.info("Created search job %d for keyword %d (status=%s)", job.id, keyword_id, status)
        return job

    def get_search_job(self, job_id: int) -> Optional[SearchJob]:
        return self.db.query(SearchJob).filter(SearchJob.id == job_id).first()

    def get_search_jobs_for_keyword(self, keyword_id: int) -> list[SearchJob]:
        return (
            self.db.query(SearchJob)
            .filter(SearchJob.keyword_id == keyword_id)
            .order_by(SearchJob.started_at.desc().nullslast())
            .all()
        )

    def get_all_search_jobs(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> list[SearchJob]:
        return (
            self.db.query(SearchJob)
            .order_by(SearchJob.started_at.desc().nullslast())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def update_job_status(
        self,
        job: SearchJob,
        status: str,
        total_results: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> SearchJob:
        """Update a search job's status and timestamps."""
        if status not in SEARCH_STATUSES:
            raise ValueError(f"Invalid status: {status}. Must be one of {SEARCH_STATUSES}")

        now = datetime.now(timezone.utc)
        job.status = status

        if status == "RUNNING" and job.started_at is None:
            job.started_at = now

        if status in ("COMPLETED", "PARTIAL", "FAILED"):
            job.completed_at = now

        if total_results is not None:
            job.total_results = total_results

        if error_message is not None:
            job.error_message = error_message

        self.db.commit()
        self.db.refresh(job)
        logger.info(
            "Search job %d updated: status=%s, results=%s, error=%s",
            job.id, status, total_results, error_message,
        )
        return job

    # ------------------------------------------------------------------
    # Keyword search expansion
    # ------------------------------------------------------------------
    async def search_keyword(
        self,
        keyword_id: int,
        max_posts: int = DEFAULT_MAX_POSTS_PER_KEYWORD,
        client: Optional[ThreadsClient] = None,
    ) -> dict:
        """Search a single keyword and collect matching posts.

        Returns a dict with job info and collection statistics.
        Any failure is recorded but does NOT raise (so other keywords continue).
        """
        keyword = self.db.query(Keyword).filter(Keyword.id == keyword_id).first()
        if not keyword:
            return {
                "keyword_id": keyword_id,
                "status": "FAILED",
                "error": f"Keyword {keyword_id} not found",
                "posts_collected": 0,
                "duplicates_skipped": 0,
            }

        # Create or get the latest search job
        job = self.create_search_job(keyword_id, status="QUEUED")

        try:
            self.update_job_status(job, status="RUNNING")

            if client is None:
                # No ThreadsClient provided — mark as PARTIAL (cannot execute without API client)
                self.update_job_status(
                    job, status="PARTIAL",
                    total_results=0,
                    error_message="No Threads API client available. Import-based workflow only.",
                )
                return {
                    "keyword_id": keyword_id,
                    "keyword": keyword.keyword,
                    "job_id": job.id,
                    "status": "PARTIAL",
                    "posts_collected": 0,
                    "duplicates_skipped": 0,
                    "message": "Search queued but no Threads API client available. Use import workflow.",
                }

            # Perform the actual API search
            search_result = await client.search_keyword(
                keyword=keyword.keyword,
                search_type="RECENT",
                max_results=max_posts,
            )

            posts_data = search_result.get("data", [])
            if not isinstance(posts_data, list):
                posts_data = []

            # Normalize and deduplicate posts
            posts_collected, duplicates_skipped = self._normalize_and_save_posts(
                posts_data, keyword_id
            )

            # Determine final status
            if posts_data and posts_collected > 0:
                final_status = "COMPLETED"
            elif posts_data and posts_collected == 0:
                final_status = "PARTIAL"  # All were duplicates
            else:
                final_status = "COMPLETED"  # No results from API is still completed

            self.update_job_status(
                job, status=final_status, total_results=len(posts_data)
            )

            return {
                "keyword_id": keyword_id,
                "keyword": keyword.keyword,
                "job_id": job.id,
                "status": final_status,
                "posts_collected": posts_collected,
                "duplicates_skipped": duplicates_skipped,
                "total_results": len(posts_data),
            }

        except ThreadsApiError as exc:
            # Permanent errors (auth/permission) -> FAILED
            # Retryable errors that exhausted retries -> FAILED
            is_permanent = exc.is_permanent
            final_status = "FAILED"

            self.update_job_status(
                job, status=final_status,
                total_results=0,
                error_message=str(exc),
            )

            logger.warning(
                "Keyword search %d failed (%s): %s",
                keyword_id, "permanent" if is_permanent else "retries exhausted", exc,
            )

            return {
                "keyword_id": keyword_id,
                "keyword": keyword.keyword,
                "job_id": job.id,
                "status": final_status,
                "posts_collected": 0,
                "duplicates_skipped": 0,
                "error": str(exc),
                "is_permanent": is_permanent,
            }

        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Unexpected error searching keyword %d", keyword_id)
            self.update_job_status(
                job, status="FAILED",
                total_results=0,
                error_message=str(exc),
            )
            return {
                "keyword_id": keyword_id,
                "keyword": keyword.keyword,
                "job_id": job.id,
                "status": "FAILED",
                "posts_collected": 0,
                "duplicates_skipped": 0,
                "error": str(exc),
            }

    async def search_all_keywords(
        self,
        request_budget: int = DEFAULT_REQUEST_BUDGET,
        max_posts_per_keyword: int = DEFAULT_MAX_POSTS_PER_KEYWORD,
        throttle_delay: float = DEFAULT_THROTTLE_DELAY_SECONDS,
        client: Optional[ThreadsClient] = None,
        limit_keywords: Optional[int] = None,
    ) -> dict:
        """Search all available (NOT_STARTED) keywords in sequence with throttling.

        Respects request budget — stops when budget is exhausted.
        A failed keyword does NOT stop other keywords from being searched.
        """
        # Get keywords that haven't been searched yet (NOT_STARTED or no search jobs)
        keywords = self._get_unsearched_keywords(limit=limit_keywords)

        if not keywords:
            return {
                "status": "COMPLETED",
                "message": "No unsearched keywords found",
                "total_keywords": 0,
                "results": [],
                "budget_remaining": request_budget,
            }

        results = []
        budget_remaining = request_budget

        for keyword in keywords:
            if budget_remaining <= 0:
                results.append({
                    "keyword_id": keyword.id,
                    "keyword": keyword.keyword,
                    "status": "QUEUED",
                    "message": "Request budget exhausted — deferred to next run",
                })
                continue

            # Throttle between requests
            if client is not None and len(results) > 0:
                await asyncio.sleep(throttle_delay)

            result = await self.search_keyword(
                keyword_id=keyword.id,
                max_posts=max_posts_per_keyword,
                client=client,
            )
            results.append(result)

            # Consume budget (1 request per keyword search)
            budget_remaining -= 1

        # Determine overall status
        failed_count = sum(1 for r in results if r["status"] == "FAILED")
        completed_count = sum(1 for r in results if r["status"] in ("COMPLETED", "PARTIAL"))

        if failed_count == len(results) and len(results) > 0:
            overall_status = "PARTIAL"
        elif failed_count > 0:
            overall_status = "PARTIAL"
        else:
            overall_status = "COMPLETED"

        return {
            "status": overall_status,
            "total_keywords": len(keywords),
            "searched_count": len(results),
            "budget_remaining": max(budget_remaining, 0),
            "results": results,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _get_unsearched_keywords(
        self,
        limit: Optional[int] = None,
    ) -> list[Keyword]:
        """Get keywords that have no COMPLETED search job yet."""
        # Subquery: keyword IDs that have at least one COMPLETED search job
        completed_keyword_ids = (
            self.db.query(SearchJob.keyword_id)
            .filter(SearchJob.status == "COMPLETED")
            .distinct()
        )

        query = self.db.query(Keyword).filter(
            ~Keyword.id.in_(completed_keyword_ids)
        )

        if limit:
            query = query.limit(limit)

        return query.order_by(Keyword.created_at.asc()).all()

    def _normalize_and_save_posts(
        self,
        posts_data: list[dict],
        originating_keyword_id: int,
    ) -> tuple[int, int]:
        """Normalize API post data, save to DB, and deduplicate.

        Returns (posts_collected, duplicates_skipped).
        """
        posts_collected = 0
        duplicates_skipped = 0

        # Ensure a default source exists
        source = (
            self.db.query(Source)
            .filter_by(name="Threads API", provider="threads")
            .first()
        )
        if not source:
            source = Source(name="Threads API", provider="threads", status="active")
            self.db.add(source)
            self.db.flush()

        for post_data in posts_data:
            external_id = post_data.get("id") or post_data.get("external_id")
            if not external_id:
                continue

            # Deduplication: check if post already exists
            existing = (
                self.db.query(Post)
                .filter(Post.external_id == str(external_id))
                .first()
            )
            if existing:
                duplicates_skipped += 1
                # Still associate keyword if not already associated
                self._associate_post_keyword(existing.id, originating_keyword_id)
                continue

            # Normalize post fields (PLAN.md section 6.1)
            post = Post(
                external_id=str(external_id),
                source_id=source.id,
                username=post_data.get("username"),
                content=post_data.get("text") or post_data.get("content") or "",
                cleaned_content=None,  # NLP cleaning done in Phase 4 separately
                permalink=post_data.get("permalink"),
                media_type=post_data.get("media_type"),
                is_reply=bool(post_data.get("is_reply", False)),
                created_at=post_data.get("created_at"),
                likes_count=post_data.get("like_count") or post_data.get("likes_count"),
                replies_count=post_data.get("reply_count") or post_data.get("replies_count"),
            )
            self.db.add(post)
            self.db.flush()
            posts_collected += 1

            # Associate post with originating keyword
            self._associate_post_keyword(post.id, originating_keyword_id)

        self.db.commit()
        return posts_collected, duplicates_skipped

    def _associate_post_keyword(
        self,
        post_id: int,
        keyword_id: int,
        relevance_score: Optional[float] = None,
    ) -> None:
        """Associate a post with a keyword (avoiding duplicates)."""
        existing = (
            self.db.query(PostKeyword)
            .filter_by(post_id=post_id, keyword_id=keyword_id)
            .first()
        )
        if not existing:
            assoc = PostKeyword(
                post_id=post_id,
                keyword_id=keyword_id,
                relevance_score=relevance_score,
            )
            self.db.add(assoc)
            self.db.flush()

    def close(self):
        self.db.close()


__all__ = [
    "SearchExpansionService",
    "SEARCH_STATUSES",
    "DEFAULT_REQUEST_BUDGET",
    "DEFAULT_MAX_POSTS_PER_KEYWORD",
    "DEFAULT_THROTTLE_DELAY_SECONDS",
]
