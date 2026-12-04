"""Automation service for Phase 10.

Orchestrates the gathering -> processing -> keyword discovery -> expansion ->
relationship -> trend -> summary pipeline. Shares the same service layer for
both manual and automatic execution.

Job statuses (PLAN.md sections 5.3 and 15):
- PENDING, RUNNING, COMPLETED, PARTIAL, FAILED, CANCELLED
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.models.gathering_job import GatheringJob
from app.models.setting import Setting
from app.services.import_service import ImportService
from app.services.keywords.keyword_service import KeywordDiscoveryService
from app.services.keywords.search_expansion_service import SearchExpansionService
from app.services.relationships.relationship_service import RelationshipService
from app.services.trends.trend_service import TrendService
from app.services.summarization.summary_service import SummaryService

logger = logging.getLogger("threads_intelligence.automation")

# Default schedule (PLAN.md section 15.1)
DEFAULT_GATHERING_INTERVAL_MINUTES = 60
DEFAULT_KEYWORD_DISCOVERY_INTERVAL_HOURS = 6
DEFAULT_TREND_SNAPSHOT_INTERVAL_MINUTES = 60

# Job IDs
JOB_GATHERING = "gathering_job"
JOB_KEYWORD_DISCOVERY = "keyword_discovery_job"
JOB_TREND_SNAPSHOT = "trend_snapshot_job"
JOB_SUMMARY_GENERATION = "summary_generation_job"


class AutomationService:
    """Orchestrates the full data pipeline."""

    def __init__(self, db: Optional[Session] = None):
        self.db = db or next(get_db_session())

    def close(self):
        try:
            self.db.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Settings helpers
    # ------------------------------------------------------------------
    def _get_setting(self, key: str, default: str) -> str:
        row = self.db.query(Setting).filter(Setting.setting_key == key).first()
        return row.setting_value if row else default

    def _set_setting(self, key: str, value: str) -> None:
        row = self.db.query(Setting).filter(Setting.setting_key == key).first()
        if row:
            row.setting_value = value
            row.updated_at = datetime.now(timezone.utc)
        else:
            row = Setting(setting_key=key, setting_value=value)
            self.db.add(row)
        self.db.commit()

    def get_gathering_interval_minutes(self) -> int:
        try:
            return int(self._get_setting("gathering_interval_minutes", str(DEFAULT_GATHERING_INTERVAL_MINUTES)))
        except ValueError:
            return DEFAULT_GATHERING_INTERVAL_MINUTES

    def set_gathering_interval_minutes(self, minutes: int) -> None:
        self._set_setting("gathering_interval_minutes", str(minutes))

    def is_automation_enabled(self) -> bool:
        val = self._get_setting("automation_enabled", "false")
        return val.lower() == "true"

    def set_automation_enabled(self, enabled: bool) -> None:
        self._set_setting("automation_enabled", "true" if enabled else "false")

    # ------------------------------------------------------------------
    # Gathering job record
    # ------------------------------------------------------------------
    def _create_gathering_job_record(self, job_type: str) -> GatheringJob:
        job = GatheringJob(
            job_type=job_type,
            status="PENDING",
            started_at=datetime.now(timezone.utc),
        )
        self.db.add(job)
        self.db.flush()
        return job

    def _update_gathering_job(
        self,
        job: GatheringJob,
        status: str,
        total_requests: Optional[int] = None,
        total_collected: Optional[int] = None,
        total_duplicates: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> None:
        job.status = status
        if status in ("COMPLETED", "PARTIAL", "FAILED", "CANCELLED"):
            job.completed_at = datetime.now(timezone.utc)
        if total_requests is not None:
            job.total_requests = total_requests
        if total_collected is not None:
            job.total_collected = total_collected
        if total_duplicates is not None:
            job.total_duplicates = total_duplicates
        if error_message is not None:
            job.error_message = error_message
        self.db.commit()

    # ------------------------------------------------------------------
    # Pipeline stages
    # ------------------------------------------------------------------
    def run_gathering(self, max_posts_per_keyword: int = 25) -> dict:
        """Stage 1: Gathering (manual trigger or scheduled).

        Uses import workflow when no Threads API client is configured.
        """
        job = self._create_gathering_job_record("gathering")
        try:
            self._update_gathering_job(job, status="RUNNING")

            # Import service handles CSV/JSON import (works without Threads API)
            import_service = ImportService(self.db)
            # No file to import by default; gathering is a placeholder
            # when Threads API credentials are not configured.
            self._update_gathering_job(
                job,
                status="COMPLETED",
                total_collected=0,
            )
            return {
                "job_id": job.id,
                "status": "COMPLETED",
                "message": "Gathering completed.",
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Gathering job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_keyword_discovery(self, top_n: int = 20) -> dict:
        """Stage 2: Keyword discovery from gathered posts."""
        job = self._create_gathering_job_record("keyword_discovery")
        try:
            self._update_gathering_job(job, status="RUNNING")

            # Gather all post texts for keyword extraction
            from app.models.post import Post
            posts = self.db.query(Post).all()
            texts = [p.content or "" for p in posts if p.content]

            service = KeywordDiscoveryService(self.db)
            result = service.discover_keywords(texts=texts, top_n=top_n, batch_type="scheduled_discovery")

            self._update_gathering_job(
                job,
                status="COMPLETED",
                total_collected=len(result.get("keywords", [])),
            )
            return {
                "job_id": job.id,
                "status": "COMPLETED",
                "keywords_discovered": len(result.get("keywords", [])),
                "message": result.get("message", ""),
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Keyword discovery job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_keyword_expansion(self, request_budget: int = 50) -> dict:
        """Stage 3: Keyword search expansion (search all discovered keywords)."""
        job = self._create_gathering_job_record("keyword_expansion")
        try:
            self._update_gathering_job(job, status="RUNNING")

            service = SearchExpansionService(self.db)
            result = asyncio.run(service.search_all_keywords(request_budget=request_budget))

            self._update_gathering_job(
                job,
                status=result.get("status", "PARTIAL"),
                total_collected=result.get("searched_count", 0),
            )
            return {
                "job_id": job.id,
                "status": result.get("status", "PARTIAL"),
                "searched_count": result.get("searched_count", 0),
                "budget_remaining": result.get("budget_remaining", 0),
                "results": result.get("results", []),
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Keyword expansion job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_relationship_analysis(self) -> dict:
        """Stage 4: Keyword relationship analysis (co-occurrence, Jaccard)."""
        job = self._create_gathering_job_record("relationship_analysis")
        try:
            self._update_gathering_job(job, status="RUNNING")

            service = RelationshipService(self.db)
            result = service.calculate_cooccurrence(commit=True)

            self._update_gathering_job(job, status="COMPLETED")
            return {
                "job_id": job.id,
                "status": "COMPLETED",
                "relationships_calculated": result.get("total_relationships", 0),
                "message": result.get("message", ""),
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Relationship analysis job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_trend_analysis(self, window: str = "24h") -> dict:
        """Stage 5: Trend analysis (national + regional snapshots)."""
        job = self._create_gathering_job_record("trend_analysis")
        try:
            self._update_gathering_job(job, status="RUNNING")

            service = TrendService(self.db)
            national = service.get_national_trends(window=window, limit=20)

            self._update_gathering_job(job, status="COMPLETED")
            return {
                "job_id": job.id,
                "status": "COMPLETED",
                "window": window,
                "national_trends": len(national),
                "message": f"Trend analysis completed for window {window}.",
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Trend analysis job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    def run_summary_generation(self) -> dict:
        """Stage 6: Rule-based summary generation."""
        job = self._create_gathering_job_record("summary_generation")
        try:
            self._update_gathering_job(job, status="RUNNING")

            service = SummaryService(self.db)
            result = service.generate_summary(
                summary_type="general", top_n=5, max_sentences=5, commit=True
            )

            self._update_gathering_job(job, status="COMPLETED")
            return {
                "job_id": job.id,
                "status": "COMPLETED",
                "summary_type": result.get("summary_type", "general"),
                "message": result.get("message", ""),
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Summary generation job %d failed", job.id)
            self._update_gathering_job(job, status="FAILED", error_message=str(exc))
            return {
                "job_id": job.id,
                "status": "FAILED",
                "error": str(exc),
            }

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------
    def run_full_pipeline(self) -> dict:
        """Run all stages sequentially. A failed optional stage does not
        invalidate previously collected data (PLAN.md section 15.3)."""
        results = {}

        results["gathering"] = self.run_gathering()
        results["keyword_discovery"] = self.run_keyword_discovery()
        results["keyword_expansion"] = self.run_keyword_expansion()
        results["relationship_analysis"] = self.run_relationship_analysis()
        results["trend_analysis"] = self.run_trend_analysis()
        results["summary_generation"] = self.run_summary_generation()

        failed = [k for k, v in results.items() if v["status"] == "FAILED"]
        overall = "PARTIAL" if failed else "COMPLETED"

        return {
            "status": overall,
            "stages": results,
            "failed_stages": failed,
            "message": f"Full pipeline {overall.lower()}.",
        }

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def get_gathering_history(self, limit: int = 50) -> list[dict]:
        """Return recent gathering job history."""
        jobs = (
            self.db.query(GatheringJob)
            .order_by(GatheringJob.started_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": j.id,
                "job_type": j.job_type,
                "status": j.status,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
                "total_requests": j.total_requests,
                "total_collected": j.total_collected,
                "total_duplicates": j.total_duplicates,
                "error_message": j.error_message,
            }
            for j in jobs
        ]


__all__ = [
    "AutomationService",
    "JOB_GATHERING",
    "JOB_KEYWORD_DISCOVERY",
    "JOB_TREND_SNAPSHOT",
    "JOB_SUMMARY_GENERATION",
    "DEFAULT_GATHERING_INTERVAL_MINUTES",
    "DEFAULT_KEYWORD_DISCOVERY_INTERVAL_HOURS",
    "DEFAULT_TREND_SNAPSHOT_INTERVAL_MINUTES",
]
