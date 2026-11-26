"""Pydantic schemas for import/export."""

from typing import Optional, List
from pydantic import BaseModel, ConfigDict


class ImportResult(BaseModel):
    total_rows: int
    inserted: int
    duplicates_skipped: int
    errors: int
    error_details: List[str] = []

    model_config = ConfigDict(from_attributes=True)


class ImportPreview(BaseModel):
    total_rows: int
    sample: List[dict]
    detected_columns: List[str]
