"""Owner-filtered pgvector retrieval. SQLite scoring supports isolated tests."""

import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.integrations.gemini import GeminiProvider
from app.modules.documents.models import Document
from app.modules.retrieval.models import DocumentEmbedding
from app.modules.retrieval.schemas import SearchResult


def split_text(text: str, chunk_size: int = 1000, overlap: int = 200) -> list[str]:
    if chunk_size <= 0 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("Invalid chunk size or overlap")
    text = text.strip()
    chunks = []
    start = 0
    while start < len(text):
        chunk = text[start:start + chunk_size]
        if chunk.strip():
            chunks.append(chunk)
        if start + chunk_size >= len(text):
            break
        start += chunk_size - overlap
    return chunks


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("Embedding dimensions do not match")
    denominator = math.sqrt(sum(x*x for x in left) * sum(x*x for x in right))
    return sum(x*y for x, y in zip(left, right)) / denominator if denominator else 0.0


class RetrievalService:
    def __init__(self, db: Session, provider: GeminiProvider | None = None):
        self.db = db
        self.provider = provider or GeminiProvider()

    async def search(self, query: str, owner_id: int, document_ids: list[int], top_k: int = 5) -> list[SearchResult]:
        if not document_ids or not query.strip():
            return []
        top_k = min(max(top_k, 1), 20)
        vectors = await self.provider.embed([query])
        if len(vectors) != 1 or len(vectors[0]) != 768:
            raise ValueError("Embedding shape mismatch")
        query_vector = vectors[0]
        statement = select(DocumentEmbedding, Document).join(Document).where(
            Document.id.in_(document_ids), Document.owner_id == owner_id,
            Document.status == "ready",
            DocumentEmbedding.embedding_model == settings.gemini_embedding_model,
        )
        if self.db.bind.dialect.name == "postgresql":
            distance = DocumentEmbedding.vector.cosine_distance(query_vector)
            rows = self.db.execute(statement.add_columns(distance.label("distance")).order_by(distance).limit(top_k)).all()
            scored = [(embedding, document, 1.0 - float(distance_value))
                      for embedding, document, distance_value in rows]
        else:
            rows = self.db.execute(statement).all()
            scored = [(embedding, document, cosine_similarity(query_vector, embedding.vector))
                      for embedding, document in rows]
            scored.sort(key=lambda row: row[2], reverse=True)
            scored = scored[:top_k]
        return [SearchResult(
            chunk_id=embedding.id, document_id=document.id,
            document_name=document.original_filename, page_number=embedding.page_number,
            chunk_text=embedding.chunk_text, similarity_score=score,
        ) for embedding, document, score in scored]
