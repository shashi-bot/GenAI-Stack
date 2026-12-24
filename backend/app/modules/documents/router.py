"""Owner-scoped document library endpoints."""

import hashlib
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.integrations.storage import get_storage
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.schemas import DocumentResponse
from app.modules.documents.service import DocumentService

router = APIRouter()
ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}


def _service(db: Session) -> DocumentService:
    return DocumentService(DocumentRepository(db))


@router.post("/upload", response_model=DocumentResponse, status_code=201)
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    suffix = ALLOWED_TYPES.get(file.content_type or "")
    if not suffix or Path(file.filename or "").suffix.lower() != suffix:
        raise HTTPException(400, "Unsupported document type")
    content = await file.read(settings.max_file_size + 1)
    if len(content) > settings.max_file_size:
        raise HTTPException(413, "File size too large")
    if not content:
        raise HTTPException(400, "Document is empty")
    key = f"{user.id}/{uuid.uuid4()}{suffix}"
    storage = get_storage()
    stored = False
    try:
        storage.put(key, content, file.content_type)
        stored = True
        return _service(db).create_document({
            "original_filename": Path(file.filename).name[:255],
            "storage_key": key,
            "file_size": len(content),
            "content_type": file.content_type,
            "sha256": hashlib.sha256(content).hexdigest(),
        }, user.id)
    except Exception:
        if stored:
            storage.delete(key)
        raise


@router.get("/", response_model=list[DocumentResponse])
def list_documents(skip: int = 0, limit: int = 100, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    return _service(db).get_documents(user.id, skip, limit)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    document = _service(db).get_document(document_id, user.id)
    if not document:
        raise HTTPException(404, "Document not found")
    return document


@router.post("/{document_id}/retry", response_model=DocumentResponse)
def retry_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    document = _service(db).retry(document_id, user.id)
    if not document:
        raise HTTPException(404, "Document not found")
    return document


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service = _service(db)
    document = service.get_document(document_id, user.id)
    if not document:
        raise HTTPException(404, "Document not found")
    service.delete_document(document_id, user.id)
    get_storage().delete(document.storage_key)
