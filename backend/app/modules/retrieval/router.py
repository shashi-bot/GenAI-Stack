from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.integrations.gemini import ModelUnavailable
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.retrieval.schemas import SearchQuery, SearchResult
from app.modules.retrieval.service import RetrievalService

router = APIRouter()


@router.post("/search", response_model=list[SearchResult])
async def search(payload: SearchQuery, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return await RetrievalService(db).search(payload.query, user.id, payload.document_ids, payload.top_k)
    except ModelUnavailable as exc:
        raise HTTPException(503, "Embedding service is unavailable") from exc
