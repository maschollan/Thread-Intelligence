"""Keyword discovery service using TF-IDF + YAKE (PLAN.md section 7).

Extracts up to 20 meaningful keywords from gathered posts and replies.
No LLM is permitted.
"""

import re
import logging
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Optional

try:
    import yake
    YAKE_AVAILABLE = True
except ImportError:
    YAKE_AVAILABLE = False
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.processing.text_cleaner import clean_for_nlp, extract_hashtags
from app.services.processing.stopwords import INDONESIAN_STOPWORDS
from app.services.processing.stemmer import get_stemmer

from app.models.post import Post
from app.models.keyword import Keyword
from app.models.post_keyword import PostKeyword
from app.models.keyword_batch import KeywordBatch
from app.database.session import SessionLocal

logger = logging.getLogger("threads_intelligence.keywords")

DEFAULT_TOP_N = 20
MAX_KEYWORDS_PER_DOC = 50


class KeywordDiscoveryService:
    """Discovers meaningful keywords from gathered posts and replies."""

    def __init__(self, db: Optional[SessionLocal] = None):
        self.db = db or SessionLocal()

    # ------------------------------------------------------------------
    # Text preprocessing
    # ------------------------------------------------------------------
    def _preprocess_texts(
        self,
        texts: list[str],
        use_stemming: bool = True,
    ) -> list[str]:
        """Clean and normalize texts for keyword analysis."""
        stemmer = get_stemmer() if use_stemming else None
        cleaned = []
        for text in texts:
            cleaned_text = clean_for_nlp(
                text,
                remove_stopwords=True,
                stopwords=INDONESIAN_STOPWORDS,
                stemmer=stemmer,
            )
            if cleaned_text.strip():
                cleaned.append(cleaned_text)
        return cleaned

    # ------------------------------------------------------------------
    # TF-IDF extraction
    # ------------------------------------------------------------------
    def _extract_tfidf_keywords(
        self,
        texts: list[str],
        top_n: int = DEFAULT_TOP_N,
    ) -> dict[str, float]:
        """Extract keywords using TF-IDF scores."""
        if not texts:
            return {}

        cleaned_texts = self._preprocess_texts(texts)
        if not cleaned_texts:
            return {}

        vectorizer = TfidfVectorizer(
            max_features=1000,
            ngram_range=(1, 3),  # unigrams, bigrams, trigrams for multi-word terms
            stop_words=list(INDONESIAN_STOPWORDS),
            min_df=1,
            max_df=1.0,
        )

        try:
            tfidf_matrix = vectorizer.fit_transform(cleaned_texts)
        except ValueError:  # pragma: no cover - empty vocabulary
            return {}

        feature_names = vectorizer.get_feature_names_out()

        # Average TF-IDF score across all documents
        mean_scores = tfidf_matrix.mean(axis=0).A1

        keyword_scores: dict[str, float] = {}
        for idx, score in enumerate(mean_scores):
            if score > 0:
                keyword_scores[feature_names[idx]] = float(score)

        return keyword_scores

    # ------------------------------------------------------------------
    # YAKE extraction
    # ------------------------------------------------------------------
    def _extract_yake_keywords(
        self,
        texts: list[str],
        top_n: int = DEFAULT_TOP_N,
    ) -> dict[str, float]:
        """Extract keywords using YAKE."""
        if not texts:
            return {}

        if not YAKE_AVAILABLE:
            logger.warning("YAKE not installed, skipping YAKE keyword extraction.")
            return {}

        # Join all texts into a single document for YAKE
        combined = " ".join(texts)

        kw_extractor = yake.KeywordExtractor(
            lan="id",  # Indonesian
            n=3,  # max n-gram size
            dedupLim=0.7,
            top=top_n * 3,  # extract more, then filter
            features=None,
        )

        try:
            yake_keywords = kw_extractor.extract_keywords(combined)
        except Exception:  # pragma: no cover - YAKE failure
            return {}

        keyword_scores: dict[str, float] = {}
        for kw, score in yake_keywords:
            # YAKE score is lower = better; convert to relevance score
            relevance = 1.0 / (1.0 + score)
            keyword_scores[kw.lower()] = max(keyword_scores.get(kw.lower(), 0.0), relevance)

        return keyword_scores

    # ------------------------------------------------------------------
    # Term frequency extraction
    # ------------------------------------------------------------------
    def _extract_term_frequency(
        self,
        texts: list[str],
        top_n: int = DEFAULT_TOP_N,
    ) -> dict[str, float]:
        """Extract keywords by raw term frequency (as fallback/baseline)."""
        if not texts:
            return {}

        cleaned_texts = self._preprocess_texts(texts)
        if not cleaned_texts:
            return {}

        word_counts: Counter = Counter()
        for text in cleaned_texts:
            words = text.split()
            word_counts.update(words)

        total = sum(word_counts.values())
        if total == 0:
            return {}

        keyword_scores: dict[str, float] = {}
        for word, count in word_counts.most_common(top_n * 3):
            keyword_scores[word] = count / total

        return keyword_scores

    # ------------------------------------------------------------------
    # Combined scoring
    # ------------------------------------------------------------------
    def _combine_scores(
        self,
        tfidf_scores: dict[str, float],
        yake_scores: dict[str, float],
        tf_scores: dict[str, float],
        tfidf_weight: float = 0.5,
        yake_weight: float = 0.3,
        tf_weight: float = 0.2,
    ) -> dict[str, float]:
        """Combine multiple scoring methods into a single relevance score."""
        all_keywords = set(tfidf_scores) | set(yake_scores) | set(tf_scores)

        # Normalize each score method to [0, 1]
        def normalize(scores: dict[str, float]) -> dict[str, float]:
            if not scores:
                return {}
            max_score = max(scores.values())
            if max_score == 0:
                return {k: 0.0 for k in scores}
            return {k: v / max_score for k, v in scores.items()}

        tfidf_norm = normalize(tfidf_scores)
        yake_norm = normalize(yake_scores)
        tf_norm = normalize(tf_scores)

        combined: dict[str, float] = {}
        for kw in all_keywords:
            score = (
                tfidf_weight * tfidf_norm.get(kw, 0.0)
                + yake_weight * yake_norm.get(kw, 0.0)
                + tf_weight * tf_norm.get(kw, 0.0)
            )
            combined[kw] = round(score, 4)

        return combined

    # ------------------------------------------------------------------
    # Public API: discover keywords
    # ------------------------------------------------------------------
    def discover_keywords(
        self,
        texts: list[str],
        top_n: int = DEFAULT_TOP_N,
        batch_type: str = "discovery",
        commit: bool = True,
    ) -> dict:
        """Discover top keywords from a list of texts.

        Returns a dict with:
        - keywords: list of {keyword, normalized_keyword, frequency,
                           unique_post_count, relevance_score, first_detected,
                           last_detected, search_status, historical_frequency}
        - batch_id: ID of the keyword batch record
        - total_texts_analyzed
        """
        if not texts:
            return {
                "keywords": [],
                "batch_id": None,
                "total_texts_analyzed": 0,
                "message": "No texts provided for keyword discovery",
            }

        # Extract scores from all methods
        tfidf_scores = self._extract_tfidf_keywords(texts, top_n=top_n * 2)
        yake_scores = self._extract_yake_keywords(texts, top_n=top_n * 2)
        tf_scores = self._extract_term_frequency(texts, top_n=top_n * 2)

        combined = self._combine_scores(tfidf_scores, yake_scores, tf_scores)

        if not combined:
            return {
                "keywords": [],
                "batch_id": None,
                "total_texts_analyzed": len(texts),
                "message": "No meaningful keywords found",
            }

        # Sort by relevance score descending
        sorted_keywords = sorted(combined.items(), key=lambda x: x[1], reverse=True)
        top_keywords = sorted_keywords[:top_n]

        now = datetime.now(timezone.utc)

        # Calculate document frequency for each keyword
        cleaned_texts = self._preprocess_texts(texts)
        keyword_doc_counts: dict[str, int] = defaultdict(int)
        for text in cleaned_texts:
            words_in_doc = set(text.split())
            for kw in top_keywords:
                kw_word = kw[0]
                if kw_word in words_in_doc:
                    keyword_doc_counts[kw_word] += 1

        # Also extract hashtags as keywords
        hashtag_keywords: dict[str, int] = Counter()
        for text in texts:
            for tag in extract_hashtags(text):
                hashtag_keywords[tag.lower()] += 1

        # Build results
        results = []
        now_iso = now.isoformat()

        for keyword, relevance_score in top_keywords:
            normalized = keyword.lower().strip()
            frequency = int(tf_scores.get(keyword, 0) * len(cleaned_texts)) + hashtag_keywords.get(keyword, 0)
            unique_posts = keyword_doc_counts.get(keyword, 0)

            # Include hashtags that may not be in top_keywords
            if hashtag_keywords.get(keyword, 0) > 0 and keyword not in dict(top_keywords):
                continue

            results.append({
                "keyword": keyword,
                "normalized_keyword": normalized,
                "frequency": max(frequency, 1),
                "unique_post_count": unique_posts,
                "relevance_score": relevance_score,
                "first_detected": now_iso,
                "last_detected": now_iso,
                "search_status": "NOT_STARTED",
                "historical_frequency": max(frequency, 1),
            })

        # Sort again by relevance
        results.sort(key=lambda x: x["relevance_score"], reverse=True)

        # Persist to database
        batch_id = None
        if commit and results:
            batch_id = self._save_keywords_to_db(results, batch_type, now)

        return {
            "keywords": results,
            "batch_id": batch_id,
            "total_texts_analyzed": len(texts),
            "message": f"Discovered {len(results)} keywords from {len(texts)} texts",
        }

    # ------------------------------------------------------------------
    # Database persistence
    # ------------------------------------------------------------------
    def _save_keywords_to_db(
        self,
        keyword_results: list[dict],
        batch_type: str,
        now: datetime,
    ) -> int:
        """Save discovered keywords and their associations to the database."""
        # Create keyword batch
        batch = KeywordBatch(
            batch_type=batch_type,
            status="COMPLETED",
            started_at=now,
            completed_at=now,
        )
        self.db.add(batch)
        self.db.flush()

        # Get all posts to associate keywords with
        posts = self.db.query(Post).all()
        post_texts = {p.id: (p.content or "") for p in posts}

        # Preprocess post content for matching
        stemmer = get_stemmer()
        post_keywords_map: dict[int, set[str]] = {}
        for post_id, content in post_texts.items():
            cleaned = clean_for_nlp(
                content,
                remove_stopwords=True,
                stopwords=INDONESIAN_STOPWORDS,
                stemmer=stemmer,
            )
            post_keywords_map[post_id] = set(cleaned.split())

        # Save keywords and associations
        for kw_result in keyword_results:
            keyword = kw_result["keyword"]
            normalized = kw_result["normalized_keyword"]

            # Check if keyword already exists
            existing = (
                self.db.query(Keyword)
                .filter_by(normalized_keyword=normalized)
                .first()
            )
            if existing:
                kw_obj = existing
            else:
                kw_obj = Keyword(
                    keyword=keyword,
                    normalized_keyword=normalized,
                    created_at=now,
                )
                self.db.add(kw_obj)
                self.db.flush()

            # Associate with posts that contain this keyword
            for post_id, words in post_keywords_map.items():
                if normalized in words or keyword in words:
                    # Avoid duplicate association
                    existing_assoc = (
                        self.db.query(PostKeyword)
                        .filter_by(post_id=post_id, keyword_id=kw_obj.id)
                        .first()
                    )
                    if not existing_assoc:
                        assoc = PostKeyword(
                            post_id=post_id,
                            keyword_id=kw_obj.id,
                            relevance_score=kw_result["relevance_score"],
                            batch_id=batch.id,
                        )
                        self.db.add(assoc)

        self.db.commit()
        return batch.id

    # ------------------------------------------------------------------
    # Get keywords from database
    # ------------------------------------------------------------------
    def get_keywords_from_db(
        self,
        limit: int = DEFAULT_TOP_N,
        offset: int = 0,
    ) -> list[dict]:
        """Retrieve stored keywords from the database."""
        keywords = (
            self.db.query(Keyword)
            .order_by(Keyword.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        results = []
        for kw in keywords:
            # Count associated posts
            post_count = (
                self.db.query(PostKeyword)
                .filter_by(keyword_id=kw.id)
                .count()
            )
            results.append({
                "id": kw.id,
                "keyword": kw.keyword,
                "normalized_keyword": kw.normalized_keyword,
                "frequency": getattr(kw, "frequency", post_count),
                "unique_post_count": post_count,
                "created_at": kw.created_at.isoformat() if kw.created_at else None,
            })

        return results

    def close(self):
        self.db.close()


__all__ = ["KeywordDiscoveryService", "DEFAULT_TOP_N"]
