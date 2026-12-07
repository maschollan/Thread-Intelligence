"""Import service for CSV/JSON data import with deduplication."""

import csv
import io
import json
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

from sqlalchemy.orm import Session
from sqlalchemy import exists

from app.models.post import Post
from app.models.source import Source
from app.core.config import settings

logger = logging.getLogger("threads_intelligence.import")


class ImportService:
    """Handles CSV and JSON import of posts with deduplication."""

    MAX_IMPORT_ROWS = 50000  # Safety limit for import file size

    REQUIRED_COLUMNS = {"content"}
    OPTIONAL_COLUMNS = {
        "external_id", "source_id", "username", "cleaned_content",
        "permalink", "media_type", "is_reply", "created_at",
        "likes_count", "replies_count",
    }

    def __init__(self, db: Session):
        self.db = db

    def _ensure_default_source(self) -> Source:
        """Ensure a default 'import' source exists."""
        source = (
            self.db.query(Source)
            .filter_by(name="Import", provider="csv_json_import")
            .first()
        )
        if not source:
            source = Source(name="Import", provider="csv_json_import", status="active")
            self.db.add(source)
            self.db.flush()
        return source

    def _parse_row(self, row: Dict[str, Any], default_source_id: int) -> Dict[str, Any]:
        """Parse and validate a single import row."""
        external_id = row.get("external_id") or None
        username = row.get("username") or None
        content = row.get("content") or ""
        cleaned_content = row.get("cleaned_content") or None
        permalink = row.get("permalink") or None
        media_type = row.get("media_type") or None
        is_reply = str(row.get("is_reply", "false")).lower() in ("1", "true", "yes", "y")
        created_at = self._parse_datetime(row.get("created_at"))
        likes_count = row.get("likes_count") or None
        replies_count = row.get("replies_count") or None
        source_id = row.get("source_id") or default_source_id

        if likes_count is not None:
            try:
                likes_count = int(likes_count)
            except (ValueError, TypeError):
                likes_count = None
        if replies_count is not None:
            try:
                replies_count = int(replies_count)
            except (ValueError, TypeError):
                replies_count = None

        return {
            "external_id": external_id,
            "source_id": source_id,
            "username": username,
            "content": content,
            "cleaned_content": cleaned_content,
            "permalink": permalink,
            "media_type": media_type,
            "is_reply": is_reply,
            "created_at": created_at,
            "likes_count": likes_count,
            "replies_count": replies_count,
        }

    def _row_exists(self, external_id: Optional[str]) -> bool:
        """Check if a post with the given external_id already exists."""
        if not external_id:
            return False
        return self.db.query(
            exists().where(Post.external_id == external_id)
        ).scalar()

    @staticmethod
    def _parse_datetime(value: Any) -> Optional[datetime]:
        """Parse ISO timestamps so SQLite receives real datetime objects."""
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            return value
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            return None

    def import_from_csv(
        self, file_content: bytes, encoding: str = "utf-8"
    ) -> Dict[str, Any]:
        """Import posts from CSV content."""
        text = file_content.decode(encoding)
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)

        if len(rows) > self.MAX_IMPORT_ROWS:
            raise ValueError(
                f"File terlalu besar: {len(rows)} baris (maksimal {self.MAX_IMPORT_ROWS})"
            )

        return self._import_rows(rows)

    def import_from_json(self, file_content: bytes, encoding: str = "utf-8") -> Dict[str, Any]:
        """Import posts from JSON content (list of objects)."""
        text = file_content.decode(encoding)
        data = json.loads(text)

        if isinstance(data, dict) and "posts" in data:
            rows = data["posts"]
        elif isinstance(data, list):
            rows = data
        else:
            raise ValueError("Format JSON tidak valid. Harus berupa array objek atau objek dengan kunci 'posts'.")

        if len(rows) > self.MAX_IMPORT_ROWS:
            raise ValueError(
                f"Data terlalu besar: {len(rows)} baris (maksimal {self.MAX_IMPORT_ROWS})"
            )

        return self._import_rows(rows)

    def _import_rows(self, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Core import logic with deduplication."""
        default_source = self._ensure_default_source()
        default_source_id = default_source.id

        total_rows = len(rows)
        inserted = 0
        duplicates_skipped = 0
        errors = 0
        error_details: List[str] = []
        seen_external_ids: set = set()

        for idx, row in enumerate(rows, start=1):
            try:
                parsed = self._parse_row(row, default_source_id)

                # Validation: content is required
                if not parsed["content"]:
                    errors += 1
                    error_details.append(f"Baris {idx}: 'content' wajib diisi.")
                    continue

                external_id = parsed["external_id"]

                # Deduplication: skip if already in DB or already seen in this batch
                if external_id:
                    if external_id in seen_external_ids:
                        duplicates_skipped += 1
                        continue
                    if self._row_exists(external_id):
                        duplicates_skipped += 1
                        continue
                    seen_external_ids.add(external_id)

                post = Post(**parsed)
                self.db.add(post)
                inserted += 1

            except Exception as exc:  # pragma: no cover - defensive
                logger.exception("Gagal memproses baris %d", idx)
                errors += 1
                error_details.append(f"Baris {idx}: {str(exc)}")

        self.db.commit()

        return {
            "total_rows": total_rows,
            "inserted": inserted,
            "duplicates_skipped": duplicates_skipped,
            "errors": errors,
            "error_details": error_details,
        }

    def preview_csv(self, file_content: bytes, encoding: str = "utf-8") -> Dict[str, Any]:
        """Preview CSV content without importing."""
        text = file_content.decode(encoding)
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)

        detected_columns = reader.fieldnames or []
        sample = rows[:5]

        return {
            "total_rows": len(rows),
            "sample": sample,
            "detected_columns": detected_columns,
        }

    def preview_json(self, file_content: bytes, encoding: str = "utf-8") -> Dict[str, Any]:
        """Preview JSON content without importing."""
        text = file_content.decode(encoding)
        data = json.loads(text)

        if isinstance(data, dict) and "posts" in data:
            rows = data["posts"]
        elif isinstance(data, list):
            rows = data
        else:
            raise ValueError("Format JSON tidak valid.")

        sample = rows[:5]
        detected_columns = list(sample[0].keys()) if sample else []

        return {
            "total_rows": len(rows),
            "sample": sample,
            "detected_columns": detected_columns,
        }
