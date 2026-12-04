"""Trend analysis service (PLAN.md section 10).

Implements national and regional trend detection:
- Time-window aggregation (1 hour, 6 hours, 24 hours, 7 days, 30 days)
- Trend snapshots (post volume, reply volume, engagement, growth rate)
- Growth rate calculation (handles zero baseline)
- Trend classification (EMERGING, RISING, STABLE, DECLINING)
- Geographic detection (city/district/region keywords)
- National and regional trend endpoints
- Historical timeline

All trends are based on actual historical records — no fabricated data.
"""

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, and_
from sqlalchemy.orm import Session, joinedload

from app.models.keyword import Keyword
from app.models.post import Post
from app.models.post_keyword import PostKeyword
from app.models.reply import Reply
from app.models.trend_snapshot import TrendSnapshot
from app.models.region import Region
from app.models.post_location import PostLocation
from app.database.session import SessionLocal

logger = logging.getLogger("threads_intelligence.trends")

# Time windows (PLAN.md section 10.1)
TIME_WINDOWS = {
    "1h": timedelta(hours=1),
    "6h": timedelta(hours=6),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}

# Trend classification thresholds (PLAN.md section 10.3)
TREND_THRESHOLDS = {
    "emerging_growth": 50.0,   # Growth rate >= 50% and minimum volume
    "rising_growth": 20.0,     # Growth rate >= 20%
    "declining_growth": -20.0, # Growth rate <= -20%
    "min_volume": 5,           # Minimum observation volume
}

# Trend classifications
TREND_EMERGING = "EMERGING"
TREND_RISING = "RISING"
TREND_STABLE = "STABLE"
TREND_DECLINING = "DECLINING"

# Regional detection keywords (initial configured regions per PLAN.md section 10.5)
REGION_KEYWORDS = {
    "purwokerto": ["purwokerto", "purwokerto selatan", "purwokerto utara", "purwokerto timur", "purwokerto barat"],
    "banyumas": ["banyumas", "banyumas selatan", "banyumas utara", "banyumas timur", "banyumas barat"],
    "central_java": ["central java", "jawa tengah", "jateng", "jawa tengah selatan", "jawa tengah utara"],
}


class TrendService:
    """Calculates national and regional trends from historical data."""

    def __init__(self, db: Optional[SessionLocal] = None):
        self.db = db or SessionLocal()

    # ------------------------------------------------------------------
    # Time-window aggregation
    # ------------------------------------------------------------------
    def _get_time_window(self, window: str) -> timedelta:
        """Get timedelta for a time window string."""
        return TIME_WINDOWS.get(window, TIME_WINDOWS["24h"])

    def _count_posts_in_window(
        self,
        window: timedelta,
        region_id: Optional[int] = None,
        end_time: Optional[datetime] = None,
    ) -> int:
        """Count posts collected within a time window."""
        if end_time is None:
            end_time = datetime.now(timezone.utc)
        start_time = end_time - window

        query = self.db.query(Post).filter(
            and_(
                Post.collected_at >= start_time,
                Post.collected_at <= end_time,
            )
        )

        if region_id is not None:
            query = query.join(PostLocation).filter(
                PostLocation.region_id == region_id
            )

        return query.count()

    def _count_replies_in_window(
        self,
        window: timedelta,
        region_id: Optional[int] = None,
        end_time: Optional[datetime] = None,
    ) -> int:
        """Count replies collected within a time window."""
        if end_time is None:
            end_time = datetime.now(timezone.utc)
        start_time = end_time - window

        query = self.db.query(Reply).filter(
            and_(
                Reply.collected_at >= start_time,
                Reply.collected_at <= end_time,
            )
        )

        if region_id is not None:
            query = query.join(Post).join(PostLocation).filter(
                PostLocation.region_id == region_id
            )

        return query.count()

    # ------------------------------------------------------------------
    # Growth rate calculation (handles zero baseline)
    # ------------------------------------------------------------------
    @staticmethod
    def _calculate_growth_rate(current: int, previous: int) -> Optional[float]:
        """Calculate growth rate: ((current - previous) / previous) * 100.

        Handles zero baseline:
        - If previous == 0 and current == 0: return 0.0 (stable)
        - If previous == 0 and current > 0: return None (emerging, no baseline)
        - Otherwise: normal calculation
        """
        if previous == 0:
            if current == 0:
                return 0.0
            return None  # Emerging from zero — cannot calculate meaningful growth
        return ((current - previous) / previous) * 100.0

    # ------------------------------------------------------------------
    # Trend classification
    # ------------------------------------------------------------------
    @staticmethod
    def classify_trend(
        growth_rate: Optional[float],
        current_volume: int,
        min_volume: int = 5,
    ) -> str:
        """Classify a trend based on growth rate and volume.

        PLAN.md section 10.3: A high-volume keyword is not automatically trending.
        Trending classification should consider recent growth and minimum volume.
        """
        if current_volume < min_volume:
            return TREND_STABLE  # Not enough data to classify

        if growth_rate is None:
            # Emerging from zero baseline with sufficient volume
            return TREND_EMERGING

        if growth_rate >= TREND_THRESHOLDS["emerging_growth"]:
            return TREND_EMERGING

        if growth_rate >= TREND_THRESHOLDS["rising_growth"]:
            return TREND_RISING

        if growth_rate <= TREND_THRESHOLDS["declining_growth"]:
            return TREND_DECLINING

        return TREND_STABLE

    # ------------------------------------------------------------------
    # National trends
    # ------------------------------------------------------------------
    def get_national_trends(
        self,
        window: str = "24h",
        limit: int = 20,
    ) -> dict:
        """Get national trending keywords.

        Analyzes all collected records without a regional filter.
        Results represent the collected Threads dataset, not the entire population.
        """
        delta = self._get_time_window(window)
        end_time = datetime.now(timezone.utc)
        start_time = end_time - delta

        # Previous window for growth calculation
        prev_end = start_time
        prev_start = start_time - delta

        # Current window post counts per keyword
        current_counts = self._get_keyword_post_counts(start_time, end_time)
        # Previous window post counts per keyword
        previous_counts = self._get_keyword_post_counts(prev_start, prev_end)

        trends = []
        for keyword_id, current_count in current_counts.items():
            keyword = self.db.query(Keyword).filter(Keyword.id == keyword_id).first()
            if not keyword:
                continue

            previous_count = previous_counts.get(keyword_id, 0)
            growth_rate = self._calculate_growth_rate(current_count, previous_count)

            # Reply count in current window
            reply_count = self._count_keyword_replies_in_window(
                keyword_id, start_time, end_time
            )

            classification = self.classify_trend(
                growth_rate, current_count, TREND_THRESHOLDS["min_volume"]
            )

            trends.append({
                "keyword_id": keyword_id,
                "keyword": keyword.keyword,
                "normalized_keyword": keyword.normalized_keyword,
                "post_count": current_count,
                "reply_count": reply_count,
                "previous_post_count": previous_count,
                "growth_rate": round(growth_rate, 2) if growth_rate is not None else None,
                "classification": classification,
                "window": window,
                "captured_at": end_time.isoformat(),
            })

        # Sort by post_count descending (volume), then by growth_rate
        trends.sort(key=lambda t: (t["post_count"], t["growth_rate"] or 0), reverse=True)

        # Save trend snapshots
        self._save_trend_snapshots(trends, region_id=None, window=window, captured_at=end_time)

        return {
            "scope": "national",
            "window": window,
            "window_start": start_time.isoformat(),
            "window_end": end_time.isoformat(),
            "total_keywords": len(trends),
            "trends": trends[:limit],
            "message": f"National trends for {window} window — based on {len(trends)} keywords with data",
        }

    # ------------------------------------------------------------------
    # Regional trends
    # ------------------------------------------------------------------
    def get_regional_trends(
        self,
        region_id: int,
        window: str = "24h",
        limit: int = 20,
    ) -> dict:
        """Get regional trending keywords for a specific region.

        Results are clearly scoped to the selected region — never mixed with national.
        """
        region = self.db.query(Region).filter(Region.id == region_id).first()
        if not region:
            return {
                "scope": "regional",
                "region_id": region_id,
                "region_name": None,
                "window": window,
                "total_keywords": 0,
                "trends": [],
                "message": f"Region {region_id} not found",
            }

        delta = self._get_time_window(window)
        end_time = datetime.now(timezone.utc)
        start_time = end_time - delta
        prev_end = start_time
        prev_start = start_time - delta

        # Current window post counts per keyword in this region
        current_counts = self._get_keyword_post_counts_in_region(
            region_id, start_time, end_time
        )
        previous_counts = self._get_keyword_post_counts_in_region(
            region_id, prev_start, prev_end
        )

        trends = []
        for keyword_id, current_count in current_counts.items():
            keyword = self.db.query(Keyword).filter(Keyword.id == keyword_id).first()
            if not keyword:
                continue

            previous_count = previous_counts.get(keyword_id, 0)
            growth_rate = self._calculate_growth_rate(current_count, previous_count)

            reply_count = self._count_keyword_replies_in_region(
                keyword_id, region_id, start_time, end_time
            )

            classification = self.classify_trend(
                growth_rate, current_count, TREND_THRESHOLDS["min_volume"]
            )

            trends.append({
                "keyword_id": keyword_id,
                "keyword": keyword.keyword,
                "normalized_keyword": keyword.normalized_keyword,
                "post_count": current_count,
                "reply_count": reply_count,
                "previous_post_count": previous_count,
                "growth_rate": round(growth_rate, 2) if growth_rate is not None else None,
                "classification": classification,
                "window": window,
                "captured_at": end_time.isoformat(),
            })

        trends.sort(key=lambda t: (t["post_count"], t["growth_rate"] or 0), reverse=True)

        # Save trend snapshots with region_id
        self._save_trend_snapshots(trends, region_id=region_id, window=window, captured_at=end_time)

        return {
            "scope": "regional",
            "region_id": region_id,
            "region_name": region.name,
            "region_type": region.region_type,
            "window": window,
            "window_start": start_time.isoformat(),
            "window_end": end_time.isoformat(),
            "total_keywords": len(trends),
            "trends": trends[:limit],
            "message": f"Regional trends for {region.name} ({window} window) — based on collected data only",
        }

    # ------------------------------------------------------------------
    # Historical timeline
    # ------------------------------------------------------------------
    def get_historical_timeline(
        self,
        keyword_id: int,
        window: str = "24h",
        num_periods: int = 7,
        region_id: Optional[int] = None,
    ) -> dict:
        """Get historical timeline for a keyword across multiple time periods.

        Uses consistent windows for historical comparison.
        """
        keyword = self.db.query(Keyword).filter(Keyword.id == keyword_id).first()
        if not keyword:
            return {
                "keyword_id": keyword_id,
                "keyword": None,
                "timeline": [],
                "message": f"Keyword {keyword_id} not found",
            }

        delta = self._get_time_window(window)
        end_time = datetime.now(timezone.utc)

        timeline = []
        for i in range(num_periods - 1, -1, -1):
            period_end = end_time - (i * delta)
            period_start = period_end - delta

            post_count = self._count_keyword_posts_in_window(
                keyword_id, period_start, period_end, region_id
            )
            reply_count = self._count_keyword_replies_in_window(
                keyword_id, period_start, period_end, region_id
            )

            timeline.append({
                "period_start": period_start.isoformat(),
                "period_end": period_end.isoformat(),
                "post_count": post_count,
                "reply_count": reply_count,
            })

        return {
            "keyword_id": keyword_id,
            "keyword": keyword.keyword,
            "window": window,
            "num_periods": num_periods,
            "region_id": region_id,
            "timeline": timeline,
        }

    # ------------------------------------------------------------------
    # Trend snapshots (latest)
    # ------------------------------------------------------------------
    def get_latest_trend_snapshots(
        self,
        region_id: Optional[int] = None,
        limit: int = 50,
    ) -> dict:
        """Get the latest trend snapshots from the database."""
        query = self.db.query(TrendSnapshot)

        if region_id is not None:
            query = query.filter(TrendSnapshot.region_id == region_id)
        else:
            query = query.filter(TrendSnapshot.region_id.is_(None))  # National only

        # Get latest snapshot per keyword
        snapshots = query.order_by(TrendSnapshot.captured_at.desc()).limit(limit).all()

        results = []
        for snap in snapshots:
            keyword = self.db.query(Keyword).filter(Keyword.id == snap.keyword_id).first()
            results.append({
                "keyword_id": snap.keyword_id,
                "keyword": keyword.keyword if keyword else None,
                "region_id": snap.region_id,
                "post_count": snap.post_count,
                "reply_count": snap.reply_count,
                "engagement_count": snap.engagement_count,
                "growth_rate": snap.growth_rate,
                "captured_at": snap.captured_at.isoformat() if snap.captured_at else None,
            })

        return {
            "scope": "regional" if region_id else "national",
            "region_id": region_id,
            "total": len(results),
            "snapshots": results,
        }

    # ------------------------------------------------------------------
    # Emerging trends
    # ------------------------------------------------------------------
    def get_emerging_trends(
        self,
        window: str = "24h",
        limit: int = 10,
    ) -> dict:
        """Get emerging trends (high growth from zero or low baseline)."""
        national = self.get_national_trends(window=window, limit=limit * 3)

        emerging = [
            t for t in national["trends"]
            if t["classification"] == "EMERGING"
        ][:limit]

        return {
            "scope": "national",
            "window": window,
            "classification": "EMERGING",
            "total": len(emerging),
            "trends": emerging,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _get_keyword_post_counts(
        self,
        start_time: datetime,
        end_time: datetime,
    ) -> dict[int, int]:
        """Get post counts per keyword in a time window (national)."""
        results = (
            self.db.query(PostKeyword.keyword_id, func.count(Post.id).label("count"))
            .join(Post, Post.id == PostKeyword.post_id)
            .filter(
                and_(
                    Post.collected_at >= start_time,
                    Post.collected_at <= end_time,
                )
            )
            .group_by(PostKeyword.keyword_id)
            .all()
        )
        return {r.keyword_id: r.count for r in results}

    def _get_keyword_post_counts_in_region(
        self,
        region_id: int,
        start_time: datetime,
        end_time: datetime,
    ) -> dict[int, int]:
        """Get post counts per keyword in a time window for a region."""
        results = (
            self.db.query(PostKeyword.keyword_id, func.count(Post.id).label("count"))
            .join(Post, Post.id == PostKeyword.post_id)
            .join(PostLocation, PostLocation.post_id == Post.id)
            .filter(
                and_(
                    Post.collected_at >= start_time,
                    Post.collected_at <= end_time,
                    PostLocation.region_id == region_id,
                )
            )
            .group_by(PostKeyword.keyword_id)
            .all()
        )
        return {r.keyword_id: r.count for r in results}

    def _count_keyword_posts_in_window(
        self,
        keyword_id: int,
        start_time: datetime,
        end_time: datetime,
        region_id: Optional[int] = None,
    ) -> int:
        """Count posts for a specific keyword in a time window."""
        query = (
            self.db.query(Post)
            .join(PostKeyword, PostKeyword.post_id == Post.id)
            .filter(
                and_(
                    PostKeyword.keyword_id == keyword_id,
                    Post.collected_at >= start_time,
                    Post.collected_at <= end_time,
                )
            )
        )

        if region_id is not None:
            query = query.join(PostLocation).filter(
                PostLocation.region_id == region_id
            )

        return query.distinct().count()

    def _count_keyword_replies_in_window(
        self,
        keyword_id: int,
        start_time: datetime,
        end_time: datetime,
        region_id: Optional[int] = None,
    ) -> int:
        """Count replies for posts associated with a keyword in a time window."""
        query = (
            self.db.query(Reply)
            .join(Post, Post.id == Reply.parent_post_id)
            .join(PostKeyword, PostKeyword.post_id == Post.id)
            .filter(
                and_(
                    PostKeyword.keyword_id == keyword_id,
                    Reply.collected_at >= start_time,
                    Reply.collected_at <= end_time,
                )
            )
        )

        if region_id is not None:
            query = query.join(PostLocation).filter(
                PostLocation.region_id == region_id
            )

        return query.distinct().count()

    def _count_keyword_replies_in_region(
        self,
        keyword_id: int,
        region_id: int,
        start_time: datetime,
        end_time: datetime,
    ) -> int:
        """Count replies for a keyword in a region within a time window."""
        return self._count_keyword_replies_in_window(
            keyword_id, start_time, end_time, region_id
        )

    def _save_trend_snapshots(
        self,
        trends: list[dict],
        region_id: Optional[int],
        window: str,
        captured_at: datetime,
    ) -> None:
        """Save trend snapshots to the database."""
        from datetime import datetime

        for trend in trends:
            snapshot = TrendSnapshot(
                keyword_id=trend["keyword_id"],
                region_id=region_id,
                post_count=trend["post_count"],
                reply_count=trend["reply_count"],
                engagement_count=None,  # Engagement where available (Phase 2 nullable)
                growth_rate=trend["growth_rate"],
                captured_at=captured_at,
            )
            self.db.add(snapshot)

        self.db.commit()

    def close(self):
        self.db.close()


__all__ = [
    "TrendService",
    "TIME_WINDOWS",
    "TREND_THRESHOLDS",
    "TREND_EMERGING",
    "TREND_RISING",
    "TREND_STABLE",
    "TREND_DECLINING",
]
