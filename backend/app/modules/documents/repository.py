from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.documents.models import Document


class DocumentRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, document_id: int, owner_id: int) -> Document | None:
        return self.db.scalar(
            select(Document).where(Document.id == document_id, Document.owner_id == owner_id)
        )

    def list(self, owner_id: int, skip: int = 0, limit: int = 100) -> list[Document]:
        return list(self.db.scalars(
            select(Document).where(Document.owner_id == owner_id)
            .order_by(Document.id.desc()).offset(skip).limit(limit)
        ))

    def save(self, document: Document) -> Document:
        self.db.add(document)
        self.db.commit()
        self.db.refresh(document)
        return document

    def delete(self, document: Document) -> None:
        self.db.delete(document)
        self.db.commit()
