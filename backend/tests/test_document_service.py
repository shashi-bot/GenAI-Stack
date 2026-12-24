import hashlib

from app.modules.auth.repository import AuthRepository
from app.modules.auth.service import AuthService
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.service import DocumentService


def test_document_crud_is_owner_scoped(db, tmp_path):
    auth = AuthService(AuthRepository(db))
    alice = auth.register("alice@example.com", "strong-password")
    bob = auth.register("bob@example.com", "strong-password")
    service = DocumentService(DocumentRepository(db))
    path = tmp_path / "sample.txt"
    path.write_text("A test document")
    document = service.create_document(
        {
            "original_filename": path.name,
            "storage_key": path.name,
            "file_size": path.stat().st_size,
            "content_type": "text/plain",
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        },
        alice.id,
    )
    assert service.get_document(document.id, bob.id) is None
    assert service.get_documents(bob.id) == []
    assert service.delete_document(document.id, bob.id) is False
    assert service.extract_pages(str(path), "text/plain") == [(None, "A test document")]
    assert document.status == "pending"
    assert service.delete_document(document.id, alice.id) is True
    assert service.get_document(document.id, alice.id) is None
