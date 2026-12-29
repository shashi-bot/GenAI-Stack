from sqlalchemy import Column, Integer, String, Text, DateTime, JSON, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector
from app.core.db import Base


class DocumentEmbedding(Base):
    __tablename__ = "document_embeddings"
    __table_args__ = (Index("ix_document_embeddings_document_chunk", "document_id", "chunk_index", unique=True),)

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    chunk_text = Column(Text, nullable=False)
    vector = Column(Vector(768).with_variant(JSON, "sqlite"), nullable=False)
    embedding_model = Column(String, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    page_number = Column(Integer)
    chunking_version = Column(String(30), nullable=False, default="v1")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    document = relationship("Document", back_populates="embeddings")
