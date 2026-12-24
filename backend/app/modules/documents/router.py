"""Owner scoped upload and document endpoints."""

import logging
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.schemas import DocumentResponse, DocumentWithText
from app.modules.documents.service import DocumentService

router = APIRouter()
logger = logging.getLogger(__name__)
ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}


def _service(db: Session) -> DocumentService:
    return DocumentService(DocumentRepository(db))


@router.post("/upload", response_model=DocumentResponse, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    suffix = ALLOWED_TYPES.get(file.content_type or "")
    if not suffix or Path(file.filename or "").suffix.lower() != suffix:
        raise HTTPException(400, "Unsupported document type")
    content = await file.read(settings.max_file_size + 1)
    if len(content) > settings.max_file_size:
        raise HTTPException(413, "File size too large")
    upload_dir = Path(settings.upload_directory)
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / f"{uuid.uuid4()}{suffix}"
    try:
        path.write_bytes(content)
        service = _service(db)
        document = service.create_document(
            {
                "filename": path.name,
                "original_filename": Path(file.filename).name,
                "file_path": str(path),
                "file_size": len(content),
                "content_type": file.content_type,
            },
            current_user.id,
        )
    except Exception:
        path.unlink(missing_ok=True)
        raise
    try:
        extracted = await run_in_threadpool(service.extract_text, str(path), file.content_type)
        service.update_extracted_text(document.id, current_user.id, extracted)
    except Exception:
        logger.exception("document_extraction_failed", extra={"request_id": str(document.id)})
    return document


@router.get("/", response_model=list[DocumentResponse])
def list_documents(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _service(db).get_documents(current_user.id, skip, min(limit, 100))


@router.get("/{document_id}", response_model=DocumentWithText)
def get_document(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    document = _service(db).get_document(document_id, current_user.id)
    if not document:
        raise HTTPException(404, "Document not found")
    return document


@router.delete("/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    service = _service(db)
    document = service.get_document(document_id, current_user.id)
    if not document:
        raise HTTPException(404, "Document not found")
    service.delete_document(document_id, current_user.id)
    Path(document.file_path).unlink(missing_ok=True)
    return {"message": "Document deleted"}


@router.put("/{document_id}/reprocess")
async def reprocess_document(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    service = _service(db)
    document = service.get_document(document_id, current_user.id)
    if not document:
        raise HTTPException(404, "Document not found")
    extracted = await run_in_threadpool(service.extract_text, document.file_path, document.content_type)
    service.update_extracted_text(document.id, current_user.id, extracted)
    return {"document_id": document.id, "text_length": len(extracted)}
