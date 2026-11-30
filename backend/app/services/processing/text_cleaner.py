"""Indonesian text cleaning and normalization.

Processing steps (per PLAN.md section 6.2):
1. Normalize text to lowercase for analysis.
2. Normalize whitespace.
3. Remove unnecessary URLs from NLP input.
4. Normalize repeated characters.
5. Remove irrelevant punctuation.
6. Remove Indonesian stopwords.
7. Apply stemming where appropriate.
8. Preserve hashtags.
9. Preserve meaningful named entities.
10. Preserve original content in database.

The original text must never be overwritten by cleaned text.
"""

import re

from app.services.processing.stopwords import INDONESIAN_STOPWORDS


def normalize_whitespace(text: str) -> str:
    """Collapse multiple whitespace characters into a single space."""
    return re.sub(r"\s+", " ", text).strip()


def remove_urls(text: str) -> str:
    """Remove URLs from text while preserving surrounding words."""
    url_pattern = re.compile(r"https?://\S+|www\.\S+")
    return url_pattern.sub(" ", text)


def normalize_repeated_chars(text: str) -> str:
    """Reduce repeated characters (e.g., 'woooow' -> 'wow')."""
    return re.sub(r"(.)\1{2,}", r"\1\1", text)


def remove_punctuation(text: str) -> str:
    """Remove irrelevant punctuation but keep hashtags and alphanumerics."""
    # Keep letters, digits, whitespace, and hashtags (#word)
    text = re.sub(r"[^\w\s#]", " ", text)
    return normalize_whitespace(text)


def extract_hashtags(text: str) -> list[str]:
    """Extract hashtags from text (e.g., #teknologi -> teknologi)."""
    return re.findall(r"#(\w+)", text)


from app.services.processing.stopwords import INDONESIAN_STOPWORDS


def clean_for_nlp(
    text: str,
    remove_stopwords: bool = True,
    stopwords: set[str] | None = None,
    stemmer=None,
) -> str:
    """Full cleaning pipeline for NLP analysis.

    Returns cleaned text suitable for TF-IDF / keyword extraction.
    Original text is NOT modified by this function.
    """
    if not text:
        return ""

    if stopwords is None and remove_stopwords:
        stopwords = INDONESIAN_STOPWORDS

    cleaned = text.lower()
    cleaned = remove_urls(cleaned)
    cleaned = normalize_repeated_chars(cleaned)
    cleaned = remove_punctuation(cleaned)
    cleaned = normalize_whitespace(cleaned)

    if remove_stopwords and stopwords:
        words = [w for w in cleaned.split() if w not in stopwords]
        cleaned = " ".join(words)

    if stemmer is not None:
        try:
            cleaned = " ".join(stemmer.stem(w) for w in cleaned.split())
        except Exception:  # pragma: no cover - defensive
            pass

    return cleaned


def clean_for_display(text: str) -> str:
    """Light cleaning for display purposes (preserve original structure)."""
    if not text:
        return ""
    return normalize_whitespace(text)
