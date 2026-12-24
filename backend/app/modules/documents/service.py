"""Document lifecycle and text extraction; persistence lives in the repository."""

from pathlib import Path

import docx
import fitz

from app.modules.documents.models import Document
from app.modules.documents.repository import DocumentRepository


class DocumentService:
    def __init__(self, repository: DocumentRepository):
        self.repository = repository

    def create_document(self, document_data: dict, owner_id: int) -> Document:
        return self.repository.save(Document(**document_data, owner_id=owner_id))

    def get_document(self, document_id: int, owner_id: int) -> Document | None:
        return self.repository.get(document_id, owner_id)

    def get_documents(self, owner_id: int, skip: int = 0, limit: int = 100) -> list[Document]:
        return self.repository.list(owner_id, skip, limit)

    def update_extracted_text(self, document_id: int, owner_id: int, text: str) -> bool:
        document = self.repository.get(document_id, owner_id)
        if not document:
            return False
        document.extracted_text = text
        self.repository.save(document)
        return True

    def delete_document(self, document_id: int, owner_id: int) -> bool:
        document = self.repository.get(document_id, owner_id)
        if not document:
            return False
        self.repository.delete(document)
        return True

    @staticmethod
    def extract_text(file_path: str, content_type: str) -> str:
        if content_type == "application/pdf":
            with fitz.open(file_path) as pdf:
                return "\n".join(page.get_text() for page in pdf).strip()
        if content_type == "text/plain":
            return Path(file_path).read_text(encoding="utf-8").strip()
        if content_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            document = docx.Document(file_path)
            return "\n".join(paragraph.text for paragraph in document.paragraphs).strip()
        raise ValueError("Unsupported file type")
