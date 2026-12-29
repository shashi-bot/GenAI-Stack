import json
from contextlib import nullcontext

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.db import get_db
from app.main import app
from app.integrations.gemini import GeminiProvider, GenerationResult
from app.modules.documents.models import Document
from app.modules.retrieval.models import DocumentEmbedding


def test_auth_upload_and_owner_scoped_api(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_directory", str(tmp_path))

    async def fake_embed(self, texts):
        return [[1.0] + [0.0] * 767 for _ in texts]

    async def fake_generate(self, system_prompt, user_prompt, temperature):
        return GenerationResult("The guide says so [S1].", 20, 8)

    async def fake_stream(self, system_prompt, user_prompt, temperature):
        yield GenerationResult("**The guide** ", None, None)
        yield GenerationResult("says so [S1].", 20, 8)

    monkeypatch.setattr(GeminiProvider, "embed", fake_embed)
    monkeypatch.setattr(GeminiProvider, "generate_response", fake_generate)
    monkeypatch.setattr(GeminiProvider, "stream_response", fake_stream)
    monkeypatch.setattr("app.modules.documents.router.enqueue_document", lambda *_: True)
    monkeypatch.setattr("app.modules.chat.router.SessionLocal", lambda: nullcontext(db))

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as alice, TestClient(app) as bob:
            assert alice.get('/api/documents/').status_code == 401
            assert alice.post('/api/auth/register', json={
                'email': 'alice@example.com', 'password': 'strong-password'
            }).status_code == 201
            assert bob.post('/api/auth/register', json={
                'email': 'bob@example.com', 'password': 'strong-password'
            }).status_code == 201
            alice_token = alice.post('/api/auth/login', json={
                'email': 'alice@example.com', 'password': 'strong-password'
            }).json()['access_token']
            bob_token = bob.post('/api/auth/login', json={
                'email': 'bob@example.com', 'password': 'strong-password'
            }).json()['access_token']
            alice.headers['Authorization'] = f'Bearer {alice_token}'
            bob.headers['Authorization'] = f'Bearer {bob_token}'
            upload = alice.post('/api/documents/upload', files={
                'file': ('guide.txt', b'A useful guide', 'text/plain')
            })
            assert upload.status_code == 201, upload.text
            document_id = upload.json()['id']
            assert upload.json()['status'] == 'pending'
            assert bob.get(f'/api/documents/{document_id}').status_code == 404
            assert bob.get(f'/api/documents/{document_id}/content').status_code == 404
            downloaded = alice.get(f'/api/documents/{document_id}/content')
            assert downloaded.status_code == 200
            assert downloaded.content == b'A useful guide'
            assert bob.get('/api/documents/').json() == []
            assert bob.post('/api/chat/sessions', json={
                'title': 'Not mine', 'document_ids': [document_id]
            }).status_code == 400
            document = db.get(Document, document_id)
            document.status = 'ready'
            db.add(DocumentEmbedding(
                document_id=document_id, chunk_text='A useful guide', chunk_index=0,
                vector=[1.0] + [0.0] * 767, embedding_model=settings.gemini_embedding_model,
                chunking_version='page-v1',
            ))
            db.commit()
            created = alice.post('/api/chat/sessions', json={
                'title': 'New chat', 'document_ids': [document_id]
            })
            assert created.status_code == 201, created.text
            chat_id = created.json()['id']
            assert bob.get(f'/api/chat/sessions/{chat_id}').status_code == 404
            answer = alice.post(f'/api/chat/sessions/{chat_id}/messages', json={
                'message': 'What does the guide say?'
            })
            assert answer.status_code == 200, answer.text
            assert answer.json()['message']['citations'][0]['document_id'] == document_id
            assert answer.json()['message']['input_tokens'] == 20
            assert alice.get(f'/api/chat/sessions/{chat_id}').json()['title'] == 'What does the guide say?'
            assert bob.post(f'/api/chat/sessions/{chat_id}/messages/stream', json={
                'message': 'What does the guide say?'
            }).status_code == 404
            streamed = alice.post(f'/api/chat/sessions/{chat_id}/messages/stream', json={
                'message': 'What does the guide say?'
            })
            assert streamed.status_code == 200
            events = [json.loads(line) for line in streamed.text.splitlines()]
            assert [event['type'] for event in events] == ['delta', 'delta', 'done']
            assert ''.join(event['text'] for event in events[:-1]) == '**The guide** says so [S1].'
            assert events[-1]['message']['content'] == '**The guide** says so [S1].'
            assert events[-1]['message']['citations'][0]['document_id'] == document_id
            assert alice.get(f'/api/chat/sessions/{chat_id}').json()['title'] == 'What does the guide say?'
            assert alice.post('/api/auth/refresh').status_code == 200
            assert alice.post('/api/auth/logout').status_code == 204
            assert alice.get('/api/auth/me').status_code == 401
    finally:
        app.dependency_overrides.clear()
