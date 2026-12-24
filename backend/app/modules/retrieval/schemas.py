from pydantic import BaseModel, Field, validator
from typing import List, Dict, Any, Optional
from datetime import datetime


class EmbeddingCreate(BaseModel):
    document_id: int
    chunk_text: str
    chunk_index: int

class EmbeddingResponse(BaseModel):
    id: int
    document_id: int
    chunk_text: str
    chunk_index: int
    created_at: datetime

    class Config:
        from_attributes = True

class SearchQuery(BaseModel):
    query: str
    top_k: int = 5
    document_ids: Optional[List[int]] = None

class SearchResult(BaseModel):
    document_id: int
    chunk_text: str
    similarity_score: float
    document_name: str
