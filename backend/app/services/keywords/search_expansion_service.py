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

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.services.gathering.threads_client import (
    ThreadsApiError,
    ThreadsAuthRequiredError,
    ThreadsClient,
)
from app.models.keyword import Keyword
from app.models.search_job import SearchJob
from app.models.post import Post
from app.models.reply import Reply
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

# A keyword search is retried across runs up to this many attempts.
MAX_SEARCH_ATTEMPTS = 3

# Reply collection is bounded so one keyword cannot consume the whole budget.
DEFAULT_MAX_REPLY_POSTS = 3
DEFAULT_MAX_REPLIES_PER_POST = 10

AUTH_REQUIRED_MESSAGE = "Hubungkan akun Threads terlebih dahulu."


def _parse_datetime(value) -> Optional[datetime]:
    """Parse an API datetime, returning None when it is not valid."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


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
        """Create a new search job for a keyword.

        ``attempts`` is cumulative per keyword: the job starts at the highest
        attempt count already recorded and is incremented when it starts
        running. Without this, every retry would start at 0 and the retry
        limit would never be reached.
        """
        if status not in SEARCH_STATUSES:
            raise ValueError(f"Invalid status: {status}. Must be one of {SEARCH_STATUSES}")

        previous_attempts = (
            self.db.query(func.max(SearchJob.attempts))
            .filter(SearchJob.keyword_id == keyword_id)
            .scalar()
            or 0
        )
        job = SearchJob(
            keyword_id=keyword_id,
            status=status,
            attempts=previous_attempts,
        )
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
        increment_attempts: bool = False,
    ) -> SearchJob:
        """Update a search job's status and timestamps."""
        if status not in SEARCH_STATUSES:
            raise ValueError(f"Invalid status: {status}. Must be one of {SEARCH_STATUSES}")

        now = datetime.now(timezone.utc)
        job.status = status

        if increment_attempts:
            job.attempts = (job.attempts or 0) + 1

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
            "Search job %d updated: status=%s, results=%s, attempts=%s, error=%s",
            job.id, status, total_results, job.attempts, error_message,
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
        collect_replies: bool = True,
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

        if client is None:
            # A missing token is a configuration problem, not a partial search.
            raise ThreadsAuthRequiredError(AUTH_REQUIRED_MESSAGE)

        # Create the search job only when an API client is actually available.
        job = self.create_search_job(keyword_id, status="QUEUED")

        try:
            self.update_job_status(job, status="RUNNING", increment_attempts=True)
            keyword.search_status = "RUNNING"
            self.db.commit()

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
            (
                posts_collected,
                duplicates_skipped,
                invalid_skipped,
                new_posts,
            ) = self._normalize_and_save_posts(posts_data, keyword_id)

            replies_collected = 0
            if collect_replies and new_posts:
                replies_collected = await self._collect_replies(client, new_posts)

            # PARTIAL means some data was collected but not everything was
            # usable. An empty result set is still a completed search.
            if posts_data and invalid_skipped > 0:
                final_status = "PARTIAL"
            else:
                final_status = "COMPLETED"

            self.update_job_status(
                job, status=final_status, total_results=len(posts_data)
            )
            keyword.search_status = final_status
            self.db.commit()

            return {
                "keyword_id": keyword_id,
                "keyword": keyword.keyword,
                "job_id": job.id,
                "status": final_status,
                "posts_collected": posts_collected,
                "duplicates_skipped": duplicates_skipped,
                "replies_collected": replies_collected,
                "invalid_skipped": invalid_skipped,
                "total_results": len(posts_data),
                "attempts": job.attempts,
            }

        except ThreadsApiError as exc:
            # Permanent errors (auth/permission) -> FAILED without retrying.
            # Retryable errors stay FAILED but remain eligible until attempts
            # reach MAX_SEARCH_ATTEMPTS.
            self.db.rollback()
            self.update_job_status(
                job, status="FAILED",
                total_results=0,
                error_message=str(exc),
            )
            if exc.is_permanent:
                job.attempts = MAX_SEARCH_ATTEMPTS
            keyword = self.db.query(Keyword).filter(Keyword.id == keyword_id).first()
            if keyword:
                keyword.search_status = "FAILED"
            self.db.commit()

            logger.warning(
                "Keyword search %d failed (%s): %s",
                keyword_id, "permanent" if exc.is_permanent else "retryable", exc,
            )

            return {
                "keyword_id": keyword_id,
                "keyword": keyword.keyword if keyword else None,
                "job_id": job.id,
                "status": "FAILED",
                "posts_collected": 0,
                "duplicates_skipped": 0,
                "error": str(exc),
                "is_permanent": exc.is_permanent,
                "attempts": job.attempts,
            }

        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Unexpected error searching keyword %d", keyword_id)
            self.db.rollback()
            self.update_job_status(
                job, status="FAILED",
                total_results=0,
                error_message=str(exc),
            )
            keyword = self.db.query(Keyword).filter(Keyword.id == keyword_id).first()
            if keyword:
                keyword.search_status = "FAILED"
                self.db.commit()
            return {
                "keyword_id": keyword_id,
                "keyword": keyword.keyword if keyword else None,
                "job_id": job.id,
                "status": "FAILED",
                "posts_collected": 0,
                "duplicates_skipped": 0,
                "error": str(exc),
                "attempts": job.attempts,
            }

    async def search_all_keywords(
        self,
        request_budget: int = DEFAULT_REQUEST_BUDGET,
        max_posts_per_keyword: int = DEFAULT_MAX_POSTS_PER_KEYWORD,
        throttle_delay: float = DEFAULT_THROTTLE_DELAY_SECONDS,
        client: Optional[ThreadsClient] = None,
        limit_keywords: Optional[int] = None,
        collect_replies: bool = True,
    ) -> dict:
        """Search all available keywords in sequence with throttling.

        Respects request budget — stops when budget is exhausted.
        A failed keyword does NOT stop other keywords from being searched.
        """
        if client is None:
            raise ThreadsAuthRequiredError(AUTH_REQUIRED_MESSAGE)

        # Get keywords that haven't been searched successfully yet.
        keywords = self._get_unsearched_keywords(limit=limit_keywords)

        if not keywords:
            return {
                "status": "COMPLETED",
                "message": "No unsearched keywords found",
                "total_keywords": 0,
                "searched_count": 0,
                "budget_remaining": request_budget,
                "results": [],
            }

        results = []
        budget_remaining = request_budget
        searched_count = 0
        deferred_count = 0

        for keyword in keywords:
            if budget_remaining <= 0:
                deferred_count += 1
                results.append({
                    "keyword_id": keyword.id,
                    "keyword": keyword.keyword,
                    "status": "QUEUED",
                    "message": "Request budget exhausted — deferred to next run",
                })
                continue

            # Throttle between requests
            if len(results) > 0:
                await asyncio.sleep(throttle_delay)

            result = await self.search_keyword(
                keyword_id=keyword.id,
                max_posts=max_posts_per_keyword,
                client=client,
                collect_replies=collect_replies,
            )
            results.append(result)
            searched_count += 1

            # Consume budget (1 keyword request per search; replies are bounded)
            budget_remaining -= 1

        # Determine overall status — never report COMPLETED when work failed or
        # was deferred.
        statuses = [result["status"] for result in results]
        if statuses and all(status == "FAILED" for status in statuses):
            overall_status = "FAILED"
        elif deferred_count > 0 or any(
            status in ("FAILED", "PARTIAL", "QUEUED") for status in statuses
        ):
            overall_status = "PARTIAL"
        else:
            overall_status = "COMPLETED"

        return {
            "status": overall_status,
            "total_keywords": len(keywords),
            "searched_count": searched_count,
            "deferred_count": deferred_count,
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
        """Get keywords that are not completed or permanently exhausted."""
        completed_keyword_ids = (
            self.db.query(SearchJob.keyword_id)
            .filter(SearchJob.status.in_(("COMPLETED", "PARTIAL")))
            .distinct()
        )
        exhausted_keyword_ids = (
            self.db.query(SearchJob.keyword_id)
            .filter(
                SearchJob.status == "FAILED",
                SearchJob.attempts >= MAX_SEARCH_ATTEMPTS,
            )
            .distinct()
        )

        query = self.db.query(Keyword).filter(
            Keyword.search_status != "COMPLETED",
            ~Keyword.id.in_(completed_keyword_ids),
            ~Keyword.id.in_(exhausted_keyword_ids),
        )

        if limit:
            query = query.limit(limit)

        return (
            query.order_by(Keyword.relevance_score.desc(), Keyword.id.asc()).all()
        )

    def _normalize_and_save_posts(
        self,
        posts_data: list[dict],
        originating_keyword_id: int,
    ) -> tuple[int, int, int, list[tuple[int, str]]]:
        """Normalize API post data, save to DB, and deduplicate.

        Returns (posts_collected, duplicates_skipped, invalid_skipped,
        new_posts) where new_posts contains (database_id, external_id) pairs.
        """
        posts_collected = 0
        duplicates_skipped = 0
        invalid_skipped = 0
        new_posts: list[tuple[int, str]] = []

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
                invalid_skipped += 1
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
                created_at=_parse_datetime(post_data.get("created_at")),
                likes_count=post_data.get("like_count") or post_data.get("likes_count"),
                replies_count=post_data.get("reply_count") or post_data.get("replies_count"),
            )
            self.db.add(post)
            self.db.flush()
            posts_collected += 1
            new_posts.append((post.id, str(external_id)))

            # Associate post with originating keyword
            self._associate_post_keyword(post.id, originating_keyword_id)

        self.db.commit()
        return posts_collected, duplicates_skipped, invalid_skipped, new_posts

    async def _collect_replies(
        self,
        client: ThreadsClient,
        new_posts: list[tuple[int, str]],
    ) -> int:
        """Best-effort reply collection for a bounded number of new posts."""
        replies_collected = 0
        for post_id, external_id in new_posts[:DEFAULT_MAX_REPLY_POSTS]:
            try:
                result = await client.get_post_replies(
                    external_id,
                    max_results=DEFAULT_MAX_REPLIES_PER_POST,
                )
            except ThreadsApiError as exc:
                # Do not fail the keyword search because replies are not
                # accessible for a post.
                if exc.status_code in (401, 403):
                    logger.warning(
                        "Reply collection stopped for post %s: status=%s",
                        external_id,
                        exc.status_code,
                    )
                    break
                logger.warning(
                    "Reply collection failed for post %s: %s",
                    external_id,
                    exc,
                )
                continue
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("Reply collection error for post %s: %s", external_id, exc)
                continue

            replies_data = result.get("data") or []
            if isinstance(replies_data, list):
                replies_collected += self._save_replies(post_id, replies_data)

        return replies_collected

    def _save_replies(self, parent_post_id: int, replies_data: list[dict]) -> int:
        """Persist replies for a post without creating duplicates."""
        saved = 0
        for reply_data in replies_data:
            external_id = reply_data.get("id") or reply_data.get("external_id")
            if not external_id:
                continue
            existing = (
                self.db.query(Reply)
                .filter(Reply.external_id == str(external_id))
                .first()
            )
            if existing:
                continue
            self.db.add(
                Reply(
                    external_id=str(external_id),
                    parent_post_id=parent_post_id,
                    root_post_id=parent_post_id,
                    username=reply_data.get("username"),
                    content=reply_data.get("text") or reply_data.get("content") or "",
                    created_at=_parse_datetime(reply_data.get("created_at")),
                )
            )
            saved += 1

        if saved:
            self.db.commit()
        return saved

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
    "MAX_SEARCH_ATTEMPTS",
    "DEFAULT_MAX_REPLY_POSTS",
    "DEFAULT_MAX_REPLIES_PER_POST",
    "AUTH_REQUIRED_MESSAGE",
]
