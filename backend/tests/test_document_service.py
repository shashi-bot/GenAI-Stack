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
            "filename": path.name,
            "original_filename": path.name,
            "file_path": str(path),
            "file_size": path.stat().st_size,
            "content_type": "text/plain",
        },
        alice.id,
    )
    assert service.get_document(document.id, bob.id) is None
    assert service.get_documents(bob.id) == []
    assert service.delete_document(document.id, bob.id) is False
    assert service.extract_text(str(path), "text/plain") == "A test document"
    assert service.update_extracted_text(document.id, alice.id, "A test document") is True
    assert service.get_document(document.id, alice.id).extracted_text == "A test document"
    assert service.delete_document(document.id, alice.id) is True
    assert service.get_document(document.id, alice.id) is None
