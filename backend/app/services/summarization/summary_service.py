"""Rule-based summary service (PLAN.md section 11).

Generates summaries using statistical and extractive NLP.
No LLM, no Ollama, no external AI API.

Summary types:
- General Summary
- Top Five Trending Topics
- Keyword Summary
- Relationship Summary
- Regional Summary
- National Summary
"""

import logging
import re
from collections import defaultdict
from datetime import datetime, timezone
from typing import Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.models.keyword import Keyword
from app.models.post import Post
from app.models.reply import Reply
from app.models.summary import Summary
from app.models.region import Region
from app.database.session import SessionLocal

logger = logging.getLogger("threads_intelligence.summarization")

SUMMARY_TYPES = [
    "general",
    "top_five_trending",
    "keyword",
    "relationship",
    "regional",
    "national",
]

# Indonesian stopwords (reuse from processing module)
INDIAN_STOPWORDS = frozenset({
    "a", "ada", "adalah", "adanya", "adapun", "agak", "agaknya",
    "akan", "akankah", "akhir", "akhiri", "akhirnya",
    "aku", "akulah", "amat", "amatlah", "anda", "andalah",
    "antara", "antaranya", "apa", "apaan", "apabila", "apakah",
    "apalagi", "apatah", "atau", "ataukah", "ataupun",
    "bagai", "bagaikan", "bagaimana", "bagaimanakah", "bagaimana pun",
    "bagian", "bahwa", "bahwasnya", "banyak", "bapak", "beliau",
    "belum", "belumlah", "benar", "benarkah", "benarlah",
    "berada", "berakhirlah", "berawal", "berbagai", "berdatangan",
    "beri", "berikan", "berikut", "berikutnya", "berjumlah",
    "berkali-kali", "berkata", "berkehendak", "berkeinginan",
    "berlalu", "berlangsung", "berlebihan", "bermacam", "bermacam-macam",
    "berapa", "berapakah", "berapalah", "berapapun",
    "bertemu", "bertanya", "berturut-turut", "bertutur",
    "besar", "betul", "biasa", "biasanya",
    "boleh", "bolehkah", "bolehnya", "buat", "bukan",
    "bukankah", "bukanlah", "bulan", "bung", "cuma",
    "dahulu", "dan", "dapat", "dari", "daripada", "datang",
    "dekat", "dengan", "depan", "di", "dia", "dialah",
    "diantara", "diantaranya", "diberi", "diberikan", "diberikanlah",
    "dikemudian", "diketahui", "dikira", "distribusi", "diperbuat",
    "dipergunakan", "diperkirakan", "diperlihatkan", "diperlukan",
    "digunakan", "diibaratkan", "diingat", "diingatkan",
    "diinginkan", "dijawab", "diperbuat", "dipergunakan",
    "dimaksud", "dimaksudkan", "dimulai", "dimulai dari",
    "dimulailah", "dinyatakan", "dipaksa", "dipaparkan",
    "diperbolehkan", "dipercaya", "diperkirakan", "diperlihatkan",
    "diperlukan", "digunakan", "dimulai", "dimulai dari",
    "dipastikan", "diperhatikan", "diperkirakan", "diperlihatkan",
    "diperlukan", "digunakan", "dimulai", "dimulai dari",
    "diri", "dirinya", "disampaikan", "dimaksudkan",
    "dapat", "daripada", "datang", "dekat", "dengan",
    "do", "dong", "dua", "dulu",
    "empat", "enak", "enggak", "entah",
    "guna", "gunakan", "gunakanlah",
    "hadap", "hal", "halnya", "hampir", "hanya",
    "harus", "haruslah", "harusnya", "hendak", "hendaklah",
    "hendaknya", "hingga", "ia", "ialah", "ibarat",
    "ibaratkan", "ibaratnya", "ingat", "ingat-ingat",
    "ingin", "inginkah", "inginnya", "ini", "inikah",
    "inilah", "itu", "itukah", "itulah",
    "jadi", "jadilah", "jadinya", "jangan", "jangankan",
    "janganlah", "jari", "jawab", "jawaban", "jawabnya",
    "jelas", "jelaskan", "jelasnya", "jika", "jikalau",
    "juga", "jumlah", "jumlahnya",
    "kabila", "kadang", "kalau", "kala", "kalaupun",
    "kalian", "kami", "kamilah", "kamu", "kamulah",
    "kan", "kapan", "kapankah", "kapan pun", "karena",
    "karenanya", "kasus", "kata", "katakan", "katakanlah",
    "katanya", "ke", "keadaan", "kebetulan", "kecil",
    "kedua", "keduanya", "keinginan", "kelamaan", "kelapa",
    "keluar", "kemudian", "kemarin", "kena", "kenapa",
    "kepada", "kepadanya", "kepastian", "keras", "kerana",
    "kerap", "kira", "kira-kira", "kiranya", "kita",
    "kitalah", "klo", "kok", "kurang",
    "lagi", "lagian", "lah", "lain", "lainnya",
    "lalu", "lama", "lamanya", "lanjut", "lanjutkan",
    "lanjutnya", "lebih", "lewat", "lihat", "lihatlah",
    "mana", "masih", "masihkah", "masing", "masing-masing",
    "mau", "maupun", "melalui", "melakukan", "melakukan",
    "melihat", "melihatnya", "memang", "memastikan",
    "perlu", "perlukah", "perlunya", "persoalan", "pertama",
    "pertanyaan", "pertanyakan", "pertanyaan", "perlu",
    "masih", "masihkah", "masing", "masing-masing",
    "mau", "maupun", "melalui", "memang",
    "memastikan", "perlu", "perlukah", "perlunya",
    "memuat", "memuatkan", "memegang", "memulai", "memiliki",
    "mempunyai", "men", "menaikkan", "menambahkan",
    "menandai", "menanti", "menanti-nanti", "menanya",
    "menanyakan", "mendapat", "mendapatkan", "mendatang",
    "mendatangi", "mendatangkan", "meng", "mengapa",
    "mengatakan", "mengatakanlah", "mengetahui", "menggunakan",
    "mengucapkan", "mengucapkanlah", "menghadapkan",
    "menghasilkan", "mengira", "mengucapkan", "menjawab",
    "menjelaskan", "menjual", "menunjukkan", "menuntut",
    "menyampaikan", "menyatakan", "menyebabkan", "menyelenggarakan",
    "mereka", "merekalah", "mertua", "meski", "meskipun",
    "meyakini", "meyakinkan", "minta", "mirip", "mohon",
    "mula", "mulai", "mulailah", "mulanya", "mungkin",
    "mungkinkah", "nah", "naik", "namun", "nanti",
    "narah", "nah", "nanti", "nya",
    "oleh", "olehnya", "orang", "pada", "padahal",
    "pada", "pada", "padanya", "paling", "panjang",
    "pantas", "para", "pasti", "pastilah", "penting",
    "pentingnya", "per", "percuma", "perlu",
    "pernah", "perlu", "perlu", "pihak", "pihaknya",
    "pukul", "pula", "pun", "punya",
    "ramai", "rasa", "rasanya", "rata", "rupanya",
    "saat", "saatnya", "saja", "sajalah", "selaku",
    "selalu", "selama", "selama-lamanya", "selanjutnya",
    "seluruh", "semacam", "semakin", "semampu", "semampunya",
    "semasa", "semasih", "semua", "semua", "semua-nya",
    "sendiri", "sendirinya", "serta", "serta", "sudah",
    "sudahkah", "sudahlah", "supaya", "tadi", "tahun",
    "tahun", "tai", "taki", "tam", "tapi",
    "telah", "tempat", "templat", "tentang", "tentunya",
    "ter", "terdapat", "terhadap", "teringat", "terjadi",
    "terjadilah", "terjadi", "tersebut", "terus", "terus-terusan",
    "tetap", "tetapi", "tiap", "tiap-tiap", "tiba",
    "tidak", "tidakkah", "tidaklah", "tiga", "tujuan",
    "tul", "tulis", "tulisan", "tunggu", "tunggu-tunggu",
    "u", "ucap", "ucapnya", "ujar", "ujarnya",
    "umum", "umumnya", "ungkap", "ungkapnya", "untuk",
    "untuknya", "usah", "usaha", "usu", "walaupun",
    "waktu", "waktu", "waduh", "wah", "wahai",
    "wajib", "walaupun", "waktu", "yang",
    "sebuah",
})

__all__ = ["SummaryService", "SUMMARY_TYPES", "INDIAN_STOPWORDS"]


class SummaryService:
    """Rule-based summary service using extractive NLP."""

    def __init__(self, db: Optional[SessionLocal] = None):
        self.db = db or SessionLocal()

    # ------------------------------------------------------------------
    # Text preprocessing
    # ------------------------------------------------------------------
    def _clean_text(self, text: str) -> str:
        """Basic cleaning: lowercase, remove URLs, punctuation, stopwords."""
        if not text:
            return ""
        text = text.lower()
        text = re.sub(r"https?://\S+|www\.\S+", " ", text)
        text = re.sub(r"[^\w\s#]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        words = [w for w in text.split() if w not in INDIAN_STOPWORDS]
        return " ".join(words)

    def _split_sentences(self, text: str) -> list[str]:
        """Split text into sentences using Indonesian sentence boundaries."""
        if not text:
            return []
        # Split on period, exclamation, question mark followed by space/capital
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        sentences = [s.strip() for s in sentences if s.strip()]
        return sentences

    # ------------------------------------------------------------------
    # Sentence scoring (TF-IDF based)
    # ------------------------------------------------------------------
    def _score_sentences(
        self,
        sentences: list[str],
        top_n: int = 5,
    ) -> list[dict]:
        """Score sentences using TF-IDF and return top scored sentences."""
        if not sentences:
            return []

        cleaned_sentences = [self._clean_text(s) for s in sentences]
        # Filter out empty cleaned sentences
        valid_indices = [i for i, s in enumerate(cleaned_sentences) if s]
        if not valid_indices:
            return []

        valid_sentences = [sentences[i] for i in valid_indices]
        valid_cleaned = [cleaned_sentences[i] for i in valid_indices]

        try:
            vectorizer = TfidfVectorizer(
                max_features=500,
                stop_words=list(INDIAN_STOPWORDS),
            )
            tfidf_matrix = vectorizer.fit_transform(valid_cleaned)
        except ValueError:
            return []

        # Score each sentence by sum of TF-IDF scores
        feature_names = vectorizer.get_feature_names_out()
        scores = []
        for i, sentence in enumerate(valid_cleaned):
            words = sentence.split()
            if not words:
                score = 0.0
            else:
                word_scores = []
                for w in words:
                    if w in feature_names:
                        idx = list(feature_names).index(w)
                        word_scores.append(tfidf_matrix[i, idx])
                score = float(sum(word_scores)) / len(words) if word_scores else 0.0
            scores.append({
                "original_index": valid_indices[i],
                "sentence": valid_sentences[i],
                "cleaned": sentence,
                "score": score,
            })

        # Sort by score descending
        scores.sort(key=lambda x: x["score"], reverse=True)
        return scores[:top_n]

    # ------------------------------------------------------------------
    # Public API: Generate summary
    # ------------------------------------------------------------------
    def generate_summary(
        self,
        summary_type: str,
        region_id: Optional[int] = None,
        keyword_id: Optional[int] = None,
        top_n: int = 5,
        max_sentences: int = 5,
        commit: bool = True,
    ) -> dict:
        """Generate a rule-based summary.

        Args:
            summary_type: One of SUMMARY_TYPES
            region_id: Optional region filter (for regional/national summaries)
            keyword_id: Optional keyword filter (for keyword summary)
            top_n: Number of top items to include
            max_sentences: Maximum sentences in summary
            commit: Whether to save to database

        Returns:
            dict with summary text, source_post_ids, and metadata
        """
        if summary_type not in SUMMARY_TYPES:
            raise ValueError(
                f"Invalid summary type: {summary_type}. "
                f"Must be one of {SUMMARY_TYPES}"
            )

        # Gather relevant posts
        posts = self._get_relevant_posts(
            summary_type=summary_type,
            region_id=region_id,
            keyword_id=keyword_id,
            limit=100,
        )

        if not posts:
            return {
                "summary_type": summary_type,
                "region_id": region_id,
                "keyword_id": keyword_id,
                "content": "Tidak ada data yang cukup untuk menghasilkan ringkasan.",
                "source_post_ids": [],
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "message": "Empty dataset - no posts found for summary",
                "sentence_count": 0,
                "total_posts_analyzed": 0,
            }

        # Extract sentences from post content
        all_sentences = []
        post_sentence_map: dict[int, list[str]] = {}  # post_id -> sentences
        for post in posts:
            content = post.content or ""
            cleaned = post.cleaned_content or content
            sentences = self._split_sentences(cleaned)
            post_sentence_map[post.id] = sentences
            for s in sentences:
                all_sentences.append({
                    "text": s,
                    "post_id": post.id,
                    "post_external_id": post.external_id,
                })

        if not all_sentences:
            return {
                "summary_type": summary_type,
                "region_id": region_id,
                "keyword_id": keyword_id,
                "content": "Tidak ada kalimat yang dapat diekstrak dari data yang tersedia.",
                "source_post_ids": [p.id for p in posts],
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "message": "No sentences found in posts",
            }

        # Score sentences
        sentence_texts = [s["text"] for s in all_sentences]
        scored = self._score_sentences(sentence_texts, top_n=max_sentences * 2)

        # Select top sentences, ensuring diversity across posts
        selected_sentences = []
        seen_post_ids = set()
        for item in scored:
            post_id = item["original_index"]
            # Map back to actual post
            actual_post_id = all_sentences[post_id]["post_id"]
            if actual_post_id in seen_post_ids and len(seen_post_ids) >= 3:
                continue  # Limit sentences from same post for diversity
            selected_sentences.append(all_sentences[post_id])
            seen_post_ids.add(actual_post_id)
            if len(selected_sentences) >= max_sentences:
                break

        # Build summary content
        summary_parts = []
        for s in selected_sentences:
            summary_parts.append(s["text"])

        summary_content = " ".join(summary_parts)
        source_post_ids = list(seen_post_ids)

        # Add type-specific context
        if summary_type == "top_five_trending":
            summary_content = (
                "Top 5 topik trending berdasarkan volume dan pertumbuhan diskusi: "
                + summary_content
            )
        elif summary_type == "keyword":
            kw = (
                self.db.query(Keyword).filter(Keyword.id == keyword_id).first()
                if keyword_id else None
            )
            kw_name = kw.keyword if kw else "kata kunci"
            summary_content = (
                f"Konteks kata kunci '{kw_name}' berdasarkan postingan terkait: "
                + summary_content
            )
        elif summary_type == "regional":
            reg = (
                self.db.query(Region).filter(Region.id == region_id).first()
                if region_id else None
            )
            reg_name = reg.name if reg else "wilayah"
            summary_content = (
                f"Ringkasan diskusi di wilayah {reg_name}: " + summary_content
            )
        elif summary_type == "national":
            summary_content = (
                "Ringkasan diskusi nasional dari data yang terkumpul: "
                + summary_content
            )

        result = {
            "summary_type": summary_type,
            "region_id": region_id,
            "keyword_id": keyword_id,
            "content": summary_content,
            "source_post_ids": source_post_ids,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "message": f"Generated {summary_type} summary from {len(posts)} posts",
            "sentence_count": len(selected_sentences),
            "total_posts_analyzed": len(posts),
        }

        # Persist to database
        if commit:
            self._save_summary(result)

        return result

    # ------------------------------------------------------------------
    # Database operations
    # ------------------------------------------------------------------
    def _save_summary(self, result: dict) -> int:
        """Save summary to database."""
        generated_at = result.get("generated_at")
        if isinstance(generated_at, str):
            generated_at = datetime.fromisoformat(generated_at)

        summary = Summary(
            summary_type=result["summary_type"],
            region_id=result.get("region_id"),
            content=result["content"],
            source_post_ids=",".join(str(pid) for pid in result["source_post_ids"]),
            generated_at=generated_at,
        )
        self.db.add(summary)
        self.db.commit()
        self.db.refresh(summary)
        return summary.id

    def get_latest_summary(
        self,
        summary_type: Optional[str] = None,
        region_id: Optional[int] = None,
    ) -> Optional[dict]:
        """Get the latest summary from database."""
        query = self.db.query(Summary)
        if summary_type:
            query = query.filter(Summary.summary_type == summary_type)
        if region_id is not None:
            query = query.filter(Summary.region_id == region_id)

        summary = query.order_by(Summary.generated_at.desc()).first()
        if not summary:
            return None

        return {
            "id": summary.id,
            "summary_type": summary.summary_type,
            "region_id": summary.region_id,
            "content": summary.content,
            "source_post_ids": [
                int(pid) for pid in summary.source_post_ids.split(",") if pid
            ],
            "generated_at": summary.generated_at.isoformat()
            if summary.generated_at
            else None,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _get_relevant_posts(
        self,
        summary_type: str,
        region_id: Optional[int] = None,
        keyword_id: Optional[int] = None,
        limit: int = 100,
    ) -> list[Post]:
        """Get posts relevant to the summary type and filters."""
        query = self.db.query(Post)

        if keyword_id is not None:
            from app.models.post_keyword import PostKeyword
            query = query.join(PostKeyword).filter(
                PostKeyword.keyword_id == keyword_id
            )

        if region_id is not None:
            from app.models.post_location import PostLocation
            query = query.join(PostLocation).filter(
                PostLocation.region_id == region_id
            )

        # Order by collected_at desc to get recent posts
        query = query.order_by(Post.collected_at.desc()).limit(limit)
        return query.all()

    def close(self):
        self.db.close()

