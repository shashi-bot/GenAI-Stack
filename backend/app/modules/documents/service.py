"""Document lifecycle and format-specific text extraction."""

from pathlib import Path

import docx
import fitz

from app.modules.documents.models import Document
from app.modules.documents.repository import DocumentRepository


class DocumentService:
    def __init__(self, repository: DocumentRepository):
        self.repository = repository

    def create_document(self, document_data: dict, owner_id: int, status: str = "pending") -> Document:
        return self.repository.save(Document(**document_data, owner_id=owner_id, status=status, attempts=0))

    def get_document(self, document_id: int, owner_id: int) -> Document | None:
        return self.repository.get(document_id, owner_id)

    def get_documents(self, owner_id: int, skip: int = 0, limit: int = 100) -> list[Document]:
        return self.repository.list(owner_id, max(0, skip), min(max(limit, 1), 100))

    def retry(self, document_id: int, owner_id: int) -> Document | None:
        document = self.repository.get(document_id, owner_id)
        if not document:
            return None
        if document.status == "failed":
            document.status = "pending"
            document.error_code = None
            document.enqueued_at = None
            return self.repository.save(document)
        return document

    def delete_document(self, document_id: int, owner_id: int) -> bool:
        document = self.repository.get(document_id, owner_id)
        if not document:
            return False
        self.repository.delete(document)
        return True

    @staticmethod
    def extract_pages(file_path: str, content_type: str) -> list[tuple[int | None, str]]:
        if content_type == "application/pdf":
            with fitz.open(file_path) as pdf:
                return [(i + 1, page.get_text().strip()) for i, page in enumerate(pdf)]
        if content_type == "text/plain":
            return [(None, Path(file_path).read_text(encoding="utf-8").strip())]
        if content_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            document = docx.Document(file_path)
            return [(None, "\n".join(paragraph.text for paragraph in document.paragraphs).strip())]
        raise ValueError("Unsupported file type")
