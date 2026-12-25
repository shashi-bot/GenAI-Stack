"""Owner-scoped document library endpoints."""

import hashlib
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.integrations.storage import S3Storage, get_storage
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.schemas import DocumentResponse, UploadInitiate, UploadInstructions
from app.modules.documents.service import DocumentService
from app.modules.documents.upload_service import UploadRejected, UploadService, validate_upload
from app.modules.ingestion.dispatch import enqueue_document

router = APIRouter()
def _service(db: Session) -> DocumentService:
    return DocumentService(DocumentRepository(db))


def _s3_storage() -> S3Storage:
    storage = get_storage()
    if not isinstance(storage, S3Storage):
        raise HTTPException(409, "Direct upload requires S3 storage")
    return storage


@router.get("/upload-method")
def upload_method(user: User = Depends(get_current_user)):
    return {"method": "direct-s3" if settings.storage_backend == "s3" else "api"}


@router.post("/uploads/initiate", response_model=UploadInstructions, status_code=201)
def initiate_upload(payload: UploadInitiate, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    try:
        document, instructions = UploadService(db, _s3_storage()).initiate(user.id, payload)
    except UploadRejected as exc:
        raise HTTPException(400, str(exc)) from exc
    return UploadInstructions(document=document, upload_url=instructions["url"],
                              fields=instructions["fields"])


@router.post("/uploads/{document_id}/complete", response_model=DocumentResponse)
def complete_upload(document_id: int, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    try:
        document = UploadService(db, _s3_storage()).complete(user.id, document_id)
        enqueue_document(db, document)
        return document
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except UploadRejected as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/upload", response_model=DocumentResponse, status_code=201)
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    if settings.storage_backend == "s3":
        raise HTTPException(409, "Use signed S3 upload for this deployment")
    content = await file.read(settings.max_file_size + 1)
    try:
        name = validate_upload(file.filename or "", file.content_type or "", len(content))
    except UploadRejected as exc:
        raise HTTPException(400, str(exc)) from exc
    suffix = Path(name).suffix.lower()
    key = f"{user.id}/{uuid.uuid4()}{suffix}"
    storage = get_storage()
    stored = False
    try:
        storage.put(key, content, file.content_type)
        stored = True
        document = _service(db).create_document({
            "original_filename": name,
            "storage_key": key,
            "file_size": len(content),
            "content_type": file.content_type,
            "sha256": hashlib.sha256(content).hexdigest(),
        }, user.id)
        enqueue_document(db, document)
        return document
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


@router.get("/{document_id}/download-url")
def document_download_url(document_id: int, db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    document = _service(db).get_document(document_id, user.id)
    if document is None:
        raise HTTPException(404, "Document not found")
    if document.status == "uploading" or document.storage_key.startswith("staging/"):
        raise HTTPException(409, "Document is not verified yet")
    storage = _s3_storage()
    return {"download_url": storage.presign_download(document.storage_key)}


@router.get("/{document_id}/content")
def document_content(document_id: int, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    document = _service(db).get_document(document_id, user.id)
    if document is None:
        raise HTTPException(404, "Document not found")
    if document.status == "uploading":
        raise HTTPException(409, "Upload is not complete")
    if settings.storage_backend != "local":
        raise HTTPException(409, "Use the signed download URL")
    with get_storage().materialize(document.storage_key) as path:
        if not path.is_file():
            raise HTTPException(404, "Stored file not found")
        return FileResponse(path, media_type=document.content_type,
                            filename=document.original_filename)


@router.post("/{document_id}/retry", response_model=DocumentResponse)
def retry_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    document = _service(db).retry(document_id, user.id)
    if not document:
        raise HTTPException(404, "Document not found")
    enqueue_document(db, document)
    return document


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service = _service(db)
    document = service.get_document(document_id, user.id)
    if not document:
        raise HTTPException(404, "Document not found")
    service.delete_document(document_id, user.id)
    get_storage().delete(document.storage_key)
