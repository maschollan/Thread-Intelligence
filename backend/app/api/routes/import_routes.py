"""Import routes (CSV/JSON)."""

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.services.import_service import ImportService
from app.schemas.import_schema import ImportResult, ImportPreview

router = APIRouter(prefix="/import", tags=["Import & Export"])


@router.post("/preview/csv", response_model=ImportPreview)
async def preview_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db_session),
):
    """Preview CSV file before import."""
    content = await file.read()
    service = ImportService(db)
    return service.preview_csv(content)


@router.post("/preview/json", response_model=ImportPreview)
async def preview_json(
    file: UploadFile = File(...),
    db: Session = Depends(get_db_session),
):
    """Preview JSON file before import."""
    content = await file.read()
    service = ImportService(db)
    return service.preview_json(content)


@router.post("/csv", response_model=ImportResult)
async def import_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db_session),
):
    """Import posts from CSV file."""
    content = await file.read()
    service = ImportService(db)
    try:
        result = service.import_from_csv(content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return result


@router.post("/json", response_model=ImportResult)
async def import_json(
    file: UploadFile = File(...),
    db: Session = Depends(get_db_session),
):
    """Import posts from JSON file."""
    content = await file.read()
    service = ImportService(db)
    try:
        result = service.import_from_json(content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return result
