import hashlib

import pytest

from app.modules.auth.repository import AuthRepository
from app.modules.auth.service import AuthService
from app.integrations.gemini import GenerationResult
from app.integrations.storage import LocalStorage
from app.modules.chat.service import ABSTAIN, ChatService, title_from_question
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.service import DocumentService
from app.modules.ingestion.service import claim_document, index_document
from app.modules.retrieval.service import RetrievalService, split_text


class FakeEmbeddings:
    async def embed(self, texts):
        return [[1.0] + [0.0] * 767 for _ in texts]


class FakeModel:
    async def generate_response(self, system_prompt, user_prompt, temperature):
        assert "[S1]" in user_prompt
        return GenerationResult("The answer is in the document [S1].", 100, 12)


class UncitedModel:
    async def generate_response(self, system_prompt, user_prompt, temperature):
        return GenerationResult("An unsupported answer.", 100, 12)


class FailingEmbeddings:
    async def embed(self, texts):
        raise RuntimeError("provider unavailable")


@pytest.mark.asyncio
async def test_index_retrieve_and_chat_cite_only_owned_documents(db, tmp_path):
    auth = AuthService(AuthRepository(db))
    alice = auth.register("alice@example.com", "strong-password")
    bob = auth.register("bob@example.com", "strong-password")
    service = DocumentService(DocumentRepository(db))
    path = tmp_path / "guide.txt"
    path.write_text("Product ABC error E42 means the cache is full. Clear old cache entries.")
    document = service.create_document({
        "original_filename": "guide.txt", "storage_key": "guide.txt",
        "file_size": path.stat().st_size, "content_type": "text/plain",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }, alice.id)
    assert claim_document(db, document.id) == (document.id, alice.id)
    assert await index_document(db, document.id, alice.id, FakeEmbeddings(), LocalStorage(tmp_path)) == 1
    assert document.status == "ready"

    retrieval = RetrievalService(db, FakeEmbeddings())
    assert await retrieval.search("E42", bob.id, [document.id]) == []
    results = await retrieval.search("E42", alice.id, [document.id])
    assert len(results) == 1
    assert results[0].document_id == document.id
    with pytest.raises(ValueError, match="belong to you"):
        ChatService(db, retrieval, FakeModel()).create_session(bob.id, "Bob", [document.id])

    chat = ChatService(db, retrieval, FakeModel())
    session = chat.create_session(alice.id, "Support", [document.id])
    assert [item.id for item in session.documents] == [document.id]
    message = await chat.send_message(session.id, alice.id, "What is E42?")
    assert message.content.endswith("[S1].")
    assert message.citations[0]["document_id"] == document.id
    assert message.input_tokens == 100
    assert message.output_tokens == 12
    assert chat.get_session(session.id, bob.id) is None
    with pytest.raises(ValueError, match="Chat not found"):
        await chat.send_message(session.id, bob.id, "What is E42?")
    uncited = await ChatService(db, retrieval, UncitedModel()).send_message(session.id, alice.id, "What is E42?")
    assert uncited.content == ABSTAIN
    assert uncited.citations == []
    other_path = tmp_path / "other.txt"
    other_path.write_text("A second reusable document")
    other = service.create_document({
        "original_filename": "other.txt", "storage_key": "other.txt",
        "file_size": other_path.stat().st_size, "content_type": "text/plain",
        "sha256": hashlib.sha256(other_path.read_bytes()).hexdigest(),
    }, alice.id)
    other.status = "ready"
    db.commit()
    changed = chat.select_documents(session.id, alice.id, [other.id])
    assert [item.id for item in changed.documents] == [other.id]
    assert (await chat.send_message(session.id, alice.id, "What is E42?")).content == ABSTAIN


@pytest.mark.asyncio
async def test_failed_index_can_be_retried_without_exposing_provider_error(db, tmp_path):
    user = AuthService(AuthRepository(db)).register("retry@example.com", "strong-password")
    path = tmp_path / "retry.txt"
    path.write_text("Index this document")
    service = DocumentService(DocumentRepository(db))
    document = service.create_document({
        "original_filename": "retry.txt", "storage_key": "retry.txt",
        "file_size": path.stat().st_size, "content_type": "text/plain",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }, user.id)
    assert claim_document(db, document.id) == (document.id, user.id)
    assert await index_document(db, document.id, user.id, FailingEmbeddings(), LocalStorage(tmp_path)) == 0
    assert document.status == "failed"
    assert document.error_code == "RuntimeError"
    assert claim_document(db, document.id) is None
    assert service.retry(document.id, user.id).status == "pending"
    assert claim_document(db, document.id) == (document.id, user.id)
    assert await index_document(db, document.id, user.id, FakeEmbeddings(), LocalStorage(tmp_path)) == 1
    assert document.status == "ready"


@pytest.mark.asyncio
async def test_chat_abstains_without_indexed_evidence(db, tmp_path):
    user = AuthService(AuthRepository(db)).register("one@example.com", "strong-password")
    path = tmp_path / "empty.txt"
    path.write_text("No chunks indexed yet")
    document = DocumentService(DocumentRepository(db)).create_document({
        "original_filename": "empty.txt", "storage_key": "empty.txt",
        "file_size": path.stat().st_size, "content_type": "text/plain",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }, user.id)
    document.status = "ready"
    db.commit()
    chat = ChatService(db, RetrievalService(db, FakeEmbeddings()), FakeModel())
    session = chat.create_session(user.id, "No evidence", [document.id])
    answer = await chat.send_message(session.id, user.id, "What is not in it?")
    assert answer.content == ABSTAIN
    assert answer.citations == []


def test_chunking_does_not_add_overlap_only_chunk():
    assert split_text("abcdefghij", chunk_size=8, overlap=3) == ["abcdefgh", "fghij"]


def test_chat_title_uses_shortened_first_question():
    assert title_from_question("  How   does\nretrieval work?  ") == "How does retrieval work?"
    assert len(title_from_question("x" * 100)) == 60
