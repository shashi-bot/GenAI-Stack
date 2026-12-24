"""Owner scoped indexing and similarity search backed by PostgreSQL/pgvector."""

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
        raise ValueError("chunk_size must be positive and overlap smaller than chunk_size")
    text = text.strip()
    if not text:
        return []
    step = chunk_size - overlap
    return [text[start:start + chunk_size] for start in range(0, len(text), step)
            if text[start:start + chunk_size].strip()]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("Embedding dimensions do not match")
    denominator = math.sqrt(sum(x*x for x in left) * sum(x*x for x in right))
    return sum(x*y for x, y in zip(left, right)) / denominator if denominator else 0.0


class EmbeddingService:
    def __init__(self, db: Session, provider: GeminiProvider | None = None):
        self.db = db
        self.provider = provider or GeminiProvider()

    def _document(self, document_id: int, owner_id: int) -> Document:
        document = self.db.scalar(select(Document).where(
            Document.id == document_id, Document.owner_id == owner_id
        ))
        if not document:
            raise ValueError("Document not found")
        return document

    def validate_document_for_embeddings(self, document_id: int, owner_id: int) -> dict:
        document = self._document(document_id, owner_id)
        count = self.db.query(DocumentEmbedding).filter(
            DocumentEmbedding.document_id == document.id,
            DocumentEmbedding.embedding_model == settings.gemini_embedding_model,
        ).count()
        return {"valid": bool(document.extracted_text), "existing_embeddings": count}

    async def generate_document_embeddings(
        self, document_id: int, owner_id: int, chunk_size: int = 1000, chunk_overlap: int = 200
    ) -> int:
        document = self._document(document_id, owner_id)
        chunks = split_text(document.extracted_text or "", chunk_size, chunk_overlap)
        if not chunks:
            raise ValueError("Document has no extracted text")
        vectors = await self.provider.embed(chunks)
        if len(vectors) != len(chunks) or any(len(vector) != 768 for vector in vectors):
            raise ValueError("Embedding provider returned an unexpected vector shape")
        self.db.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == document_id).delete()
        self.db.add_all(
            DocumentEmbedding(
                document_id=document_id,
                chunk_text=chunk,
                chunk_index=index,
                vector=vector,
                embedding_model=settings.gemini_embedding_model,
            )
            for index, (chunk, vector) in enumerate(zip(chunks, vectors))
        )
        self.db.commit()
        return len(chunks)

    async def search_similar(
        self, query: str, owner_id: int, top_k: int = 5, document_ids: list[int] | None = None
    ) -> list[SearchResult]:
        top_k = max(1, min(top_k, 20))
        vector = (await self.provider.embed([query]))[0]
        if len(vector) != 768:
            raise ValueError("Embedding provider returned an unexpected vector shape")
        statement = select(DocumentEmbedding, Document).join(Document).where(
            Document.owner_id == owner_id,
            DocumentEmbedding.vector.is_not(None),
            DocumentEmbedding.embedding_model == settings.gemini_embedding_model,
        )
        if document_ids is not None:
            if not document_ids:
                return []
            statement = statement.where(Document.id.in_(document_ids))
        if self.db.bind.dialect.name == "postgresql":
            distance = DocumentEmbedding.vector.cosine_distance(vector)
            rows = self.db.execute(statement.order_by(distance).limit(top_k)).all()
            scored = [(embedding, document, 1.0 - float(self.db.scalar(
                select(distance).where(DocumentEmbedding.id == embedding.id)
            ))) for embedding, document in rows]
        else:
            rows = self.db.execute(statement).all()
            scored = [(embedding, document, cosine_similarity(vector, embedding.vector))
                      for embedding, document in rows]
            scored.sort(key=lambda item: item[2], reverse=True)
            scored = scored[:top_k]
        return [SearchResult(
            document_id=embedding.document_id,
            chunk_text=embedding.chunk_text,
            similarity_score=score,
            document_name=document.original_filename,
        ) for embedding, document, score in scored]

    def delete_document_embeddings(self, document_id: int, owner_id: int) -> int:
        self._document(document_id, owner_id)
        count = self.db.query(DocumentEmbedding).filter(DocumentEmbedding.document_id == document_id).delete()
        self.db.commit()
        return count

    def get_document_embeddings(self, document_id: int, owner_id: int) -> list[DocumentEmbedding]:
        self._document(document_id, owner_id)
        return list(self.db.scalars(select(DocumentEmbedding).where(
            DocumentEmbedding.document_id == document_id
        ).order_by(DocumentEmbedding.chunk_index)))

    def get_embedding_stats(self, owner_id: int) -> dict:
        documents = list(self.db.scalars(select(Document).where(Document.owner_id == owner_id)))
        indexed = {row[0] for row in self.db.execute(
            select(DocumentEmbedding.document_id).join(Document).where(
                Document.owner_id == owner_id,
                DocumentEmbedding.embedding_model == settings.gemini_embedding_model,
            ).distinct()
        )}
        return {"total_documents": len(documents), "documents_with_embeddings": len(indexed)}
