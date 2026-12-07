"""Keyword discovery service using TF-IDF + YAKE (PLAN.md section 7).

Extracts up to 20 meaningful keywords from gathered posts and replies.
No LLM is permitted.
"""

import logging
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func

try:
    import yake
    YAKE_AVAILABLE = True
except ImportError:
    YAKE_AVAILABLE = False
from sklearn.feature_extraction.text import TfidfVectorizer

from app.services.processing.text_cleaner import clean_for_nlp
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


def _normalize_phrase(text: str) -> str:
    """Normalize text for phrase matching while preserving word order."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text).lower()
    normalized = re.sub(r"[^\w\s]", " ", normalized, flags=re.UNICODE)
    return re.sub(r"\s+", " ", normalized).strip()


def _phrase_pattern(phrase: str) -> Optional[re.Pattern]:
    """Compile a word-boundary pattern for a normalized phrase."""
    words = [re.escape(part) for part in phrase.split() if part]
    if not words:
        return None
    return re.compile(r"(?<!\w)" + r"\s+".join(words) + r"(?!\w)", re.UNICODE)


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

    def _build_documents(self, texts: list[str]) -> list[dict[str, str]]:
        """Build raw + stemmed representations for phrase matching.

        The raw form keeps stopwords so YAKE phrases can be matched verbatim;
        the clean form uses the same normalization as TF-IDF so stemmed
        keywords can be matched reliably.
        """
        stemmer = get_stemmer()
        documents: list[dict[str, str]] = []
        for text in texts:
            documents.append(
                {
                    "raw": _normalize_phrase(text),
                    "clean": clean_for_nlp(
                        text,
                        remove_stopwords=True,
                        stopwords=INDONESIAN_STOPWORDS,
                        stemmer=stemmer,
                    ),
                }
            )
        return documents

    def _keyword_patterns(self, keyword: str) -> list[tuple[re.Pattern, str]]:
        """Return matching patterns for a keyword in both document forms."""
        patterns: list[tuple[re.Pattern, str]] = []
        seen: set[str] = set()

        raw_form = _normalize_phrase(keyword)
        raw_pattern = _phrase_pattern(raw_form)
        if raw_pattern is not None:
            patterns.append((raw_pattern, "raw"))
            seen.add(raw_form)

        clean_form = clean_for_nlp(
            keyword,
            remove_stopwords=True,
            stopwords=INDONESIAN_STOPWORDS,
            stemmer=get_stemmer(),
        ).strip()
        if clean_form and clean_form not in seen:
            clean_pattern = _phrase_pattern(clean_form)
            if clean_pattern is not None:
                patterns.append((clean_pattern, "clean"))

        return patterns

    @staticmethod
    def _count_with_patterns(
        patterns: list[tuple[re.Pattern, str]],
        document: dict[str, str],
    ) -> int:
        """Count occurrences in a document, taking the best representation."""
        count = 0
        for pattern, field in patterns:
            count = max(count, len(pattern.findall(document.get(field, ""))))
        return count

    def _count_in_documents(
        self,
        keyword: str,
        documents: list[dict[str, str]],
    ) -> tuple[int, int]:
        """Return (total occurrences, documents containing the keyword)."""
        patterns = self._keyword_patterns(keyword)
        if not patterns:
            return 0, 0

        total = 0
        document_count = 0
        for document in documents:
            count = self._count_with_patterns(patterns, document)
            if count:
                total += count
                document_count += 1
        return total, document_count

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

        documents = self._build_documents(texts)

        # Rank candidates first, then measure real occurrence counts. Taking a
        # wider candidate window lets us discard terms that do not actually
        # appear after normalization without losing the requested top_n.
        candidates = sorted(
            combined.items(), key=lambda item: item[1], reverse=True
        )[: max(top_n * 3, top_n)]

        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        results = []
        for keyword, relevance_score in candidates:
            frequency, document_count = self._count_in_documents(keyword, documents)
            if frequency <= 0:
                continue

            normalized = _normalize_phrase(keyword) or keyword.lower().strip()
            results.append(
                {
                    "keyword": keyword,
                    "normalized_keyword": normalized,
                    "frequency": frequency,
                    "unique_post_count": document_count,
                    "relevance_score": relevance_score,
                    "first_detected": now_iso,
                    "last_detected": now_iso,
                    "search_status": "NOT_STARTED",
                    "historical_frequency": frequency,
                }
            )
            if len(results) >= top_n:
                break

        # Sort again by relevance
        results.sort(key=lambda item: item["relevance_score"], reverse=True)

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
        """Save discovered keywords and their post associations.

        Frequency is measured across all supplied texts (posts and replies),
        while ``unique_post_count`` and ``PostKeyword`` associations are
        limited to actual posts.
        """
        batch = KeywordBatch(
            batch_type=batch_type,
            status="COMPLETED",
            started_at=now,
            completed_at=now,
        )
        self.db.add(batch)
        self.db.flush()

        posts = self.db.query(Post.id, Post.content).all()
        post_documents = [
            (post_id, self._build_documents([content or ""])[0])
            for post_id, content in posts
        ]

        prepared: list[tuple[Keyword, dict, list[int]]] = []

        for kw_result in keyword_results:
            normalized = kw_result["normalized_keyword"]
            patterns = self._keyword_patterns(kw_result["keyword"])

            post_matches: list[int] = []
            for post_id, document in post_documents:
                if self._count_with_patterns(patterns, document):
                    post_matches.append(post_id)

            # unique_post_count is about posts, not replies.
            kw_result["unique_post_count"] = len(post_matches)

            existing = (
                self.db.query(Keyword)
                .filter_by(normalized_keyword=normalized)
                .first()
            )
            if existing:
                kw_obj = existing
                previous_frequency = existing.frequency or 0
                kw_obj.historical_frequency = previous_frequency
                kw_obj.frequency = kw_result["frequency"]
                kw_obj.relevance_score = kw_result["relevance_score"]
                # Preserve the search lifecycle; only new keywords start fresh.
            else:
                kw_obj = Keyword(
                    keyword=kw_result["keyword"],
                    normalized_keyword=normalized,
                    frequency=kw_result["frequency"],
                    historical_frequency=kw_result["frequency"],
                    relevance_score=kw_result["relevance_score"],
                    search_status="NOT_STARTED",
                    created_at=now,
                )
                self.db.add(kw_obj)
                self.db.flush()

            prepared.append((kw_obj, kw_result, post_matches))
            # The API returns these dicts directly; expose the persisted id so
            # the UI can immediately act on a freshly discovered keyword.
            kw_result["id"] = kw_obj.id
            kw_result["created_at"] = (
                kw_obj.created_at.isoformat() if kw_obj.created_at else None
            )

        keyword_ids = [kw_obj.id for kw_obj, _, _ in prepared]
        existing_associations: set[tuple[int, int]] = set()
        if keyword_ids:
            rows = (
                self.db.query(PostKeyword.post_id, PostKeyword.keyword_id)
                .filter(PostKeyword.keyword_id.in_(keyword_ids))
                .all()
            )
            existing_associations = {(row[0], row[1]) for row in rows}

        for kw_obj, kw_result, post_matches in prepared:
            for post_id in post_matches:
                if (post_id, kw_obj.id) in existing_associations:
                    continue
                self.db.add(
                    PostKeyword(
                        post_id=post_id,
                        keyword_id=kw_obj.id,
                        relevance_score=kw_result["relevance_score"],
                        batch_id=batch.id,
                    )
                )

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
        """Retrieve stored keywords with aggregate post counts (no N+1)."""
        post_counts = dict(
            self.db.query(PostKeyword.keyword_id, func.count(PostKeyword.id))
            .group_by(PostKeyword.keyword_id)
            .all()
        )

        keywords = (
            self.db.query(Keyword)
            .order_by(Keyword.relevance_score.desc(), Keyword.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        results = []
        for kw in keywords:
            created_at = kw.created_at.isoformat() if kw.created_at else None
            results.append(
                {
                    "id": kw.id,
                    "keyword": kw.keyword,
                    "normalized_keyword": kw.normalized_keyword,
                    "frequency": kw.frequency or 0,
                    "unique_post_count": post_counts.get(kw.id, 0),
                    "relevance_score": kw.relevance_score or 0.0,
                    "search_status": kw.search_status or "NOT_STARTED",
                    "historical_frequency": kw.historical_frequency or 0,
                    "first_detected": created_at,
                    "last_detected": created_at,
                    "created_at": created_at,
                }
            )

        return results

    def close(self):
        self.db.close()


__all__ = ["KeywordDiscoveryService", "DEFAULT_TOP_N"]
