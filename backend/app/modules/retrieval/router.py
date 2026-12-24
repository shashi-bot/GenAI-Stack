from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.retrieval.schemas import SearchQuery, SearchResult
from app.modules.retrieval.service import EmbeddingService

router = APIRouter()


@router.post("/search", response_model=list[SearchResult])
async def search_embeddings(payload: SearchQuery, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return await EmbeddingService(db).search_similar(
        payload.query, current_user.id, payload.top_k, payload.document_ids
    )


@router.post("/documents/{document_id}/generate")
async def generate_document_embeddings(
    document_id: int,
    chunk_size: int = Query(1000, ge=1),
    chunk_overlap: int = Query(200, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        count = await EmbeddingService(db).generate_document_embeddings(
            document_id, current_user.id, chunk_size, chunk_overlap
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"document_id": document_id, "embeddings_count": count}


@router.delete("/documents/{document_id}")
def delete_document_embeddings(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        count = EmbeddingService(db).delete_document_embeddings(document_id, current_user.id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"document_id": document_id, "deleted_count": count}


@router.get("/documents/{document_id}")
def get_document_embeddings(document_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        embeddings = EmbeddingService(db).get_document_embeddings(document_id, current_user.id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"document_id": document_id, "embeddings_count": len(embeddings),
            "embeddings": [{"id": item.id, "chunk_index": item.chunk_index,
                            "chunk_text_preview": item.chunk_text[:100]} for item in embeddings]}


@router.get("/stats")
def get_embedding_stats(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return EmbeddingService(db).get_embedding_stats(current_user.id)
