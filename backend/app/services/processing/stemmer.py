"""Indonesian stemmer using Sastrawi (PLAN.md section 6.2 step 7, section 4.6)."""

from Sastrawi.Stemmer.StemmerFactory import StemmerFactory


class IndonesianStemmer:
    """Wrapper around Sastrawi stemmer for Indonesian text."""

    def __init__(self):
        factory = StemmerFactory()
        self._stemmer = factory.create_stemmer()

    def stem(self, text: str) -> str:
        """Stem a single word or text."""
        if not text:
            return ""
        return self._stemmer.stem(text)

    def stem_words(self, words: list[str]) -> list[str]:
        """Stem a list of words."""
        return [self.stem(word) for word in words]

    def stem_text(self, text: str) -> str:
        """Stem all words in a text string."""
        if not text:
            return ""
        words = text.split()
        stemmed = [self.stem(word) for word in words]
        return " ".join(stemmed)


# Module-level singleton for convenience
_stemmer_instance: IndonesianStemmer | None = None


def get_stemmer() -> IndonesianStemmer:
    """Get a shared stemmer instance (singleton)."""
    global _stemmer_instance
    if _stemmer_instance is None:
        _stemmer_instance = IndonesianStemmer()
    return _stemmer_instance


def stem_text(text: str) -> str:
    """Convenience function to stem text using shared stemmer."""
    return get_stemmer().stem_text(text)


__all__ = ["IndonesianStemmer", "get_stemmer", "stem_text"]
