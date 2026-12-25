import hashlib
import asyncio
from datetime import datetime, timedelta, timezone

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.db import get_db
from app.integrations.storage import S3Storage
from app.main import app
from app.modules.documents.models import Document
from app.modules.ingestion.service import claim_document
from app.modules.ingestion.service import index_document
from app.modules.documents.upload_service import cleanup_abandoned_uploads


class FakeS3:
    def __init__(self):
        self.objects = {}
        self.signed = None

    def generate_presigned_post(self, **kwargs):
        self.signed = kwargs
        return {"url": "https://example.invalid/upload", "fields": {
            "key": kwargs["Key"], "Content-Type": kwargs["Fields"]["Content-Type"],
        }}

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        assert operation == "get_object"
        assert ExpiresIn == 300
        assert Params["Bucket"] == "private-test"
        return f"https://example.invalid/download/{Params['Key']}"

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404", "Message": "Not found"}}, "HeadObject")
        content, content_type = self.objects[(Bucket, Key)]
        return {"ContentLength": len(content), "ContentType": content_type,
                "ETag": hashlib.md5(content).hexdigest()}

    def download_file(self, bucket, key, filename):
        with open(filename, "wb") as target:
            target.write(self.objects[(bucket, key)][0])

    def copy_object(self, Bucket, Key, CopySource, CopySourceIfMatch, ServerSideEncryption):
        source = self.objects[(CopySource["Bucket"], CopySource["Key"])]
        assert hashlib.md5(source[0]).hexdigest() == CopySourceIfMatch
        assert ServerSideEncryption == "AES256"
        self.objects[(Bucket, Key)] = source

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


def test_signed_upload_is_private_and_queued_only_after_verified_completion(db, monkeypatch):
    fake = FakeS3()
    storage = S3Storage("private-test", "ap-south-1", fake)
    monkeypatch.setattr(settings, "storage_backend", "s3")
    monkeypatch.setattr("app.modules.documents.router.get_storage", lambda: storage)
    monkeypatch.setattr("app.modules.documents.router.enqueue_document", lambda *_: True)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as alice, TestClient(app) as bob:
            for client, email in ((alice, "alice@example.com"), (bob, "bob@example.com")):
                assert client.post("/api/auth/register", json={
                    "email": email, "password": "strong-password",
                }).status_code == 201
                token = client.post("/api/auth/login", json={
                    "email": email, "password": "strong-password",
                }).json()["access_token"]
                client.headers["Authorization"] = f"Bearer {token}"

            content = b"Verified document text"
            payload = {"filename": "guide.txt", "content_type": "text/plain",
                       "file_size": len(content), "sha256": hashlib.sha256(content).hexdigest()}
            assert alice.get("/api/documents/upload-method").json() == {"method": "direct-s3"}
            initiated = alice.post("/api/documents/uploads/initiate", json=payload)
            assert initiated.status_code == 201, initiated.text
            document_id = initiated.json()["document"]["id"]
            staging_key = initiated.json()["fields"]["key"]
            assert initiated.json()["document"]["status"] == "uploading"
            assert fake.signed["ExpiresIn"] == 300
            assert ["content-length-range", 1, settings.max_file_size + 4096] in fake.signed["Conditions"]
            assert claim_document(db, document_id) is None
            assert alice.get(f"/api/documents/{document_id}/download-url").status_code == 409
            assert bob.post(f"/api/documents/uploads/{document_id}/complete").status_code == 404
            assert alice.post(f"/api/documents/uploads/{document_id}/complete").status_code == 409
            fake.objects[("private-test", staging_key)] = (content, "text/plain")
            completed = alice.post(f"/api/documents/uploads/{document_id}/complete")
            assert completed.status_code == 200, completed.text
            assert completed.json()["status"] == "pending"
            assert alice.post(f"/api/documents/uploads/{document_id}/complete").status_code == 200
            assert db.get(Document, document_id).storage_key == staging_key
            assert alice.get(f"/api/documents/{document_id}/download-url").status_code == 409
            assert claim_document(db, document_id)[0] == document_id

            class FakeProvider:
                async def embed(self, texts):
                    return [[1.0] + [0.0] * 767 for _ in texts]

            assert asyncio.run(index_document(db, document_id, db.get(Document, document_id).owner_id,
                                              provider=FakeProvider(), storage=storage)) == 1
            final_key = db.get(Document, document_id).storage_key
            assert db.get(Document, document_id).status == "ready"
            assert not final_key.startswith("staging/")
            assert ("private-test", final_key) in fake.objects
            assert ("private-test", staging_key) not in fake.objects
            assert bob.get(f"/api/documents/{document_id}/download-url").status_code == 404
            downloaded = alice.get(f"/api/documents/{document_id}/download-url")
            assert downloaded.json()["download_url"] == f"https://example.invalid/download/{final_key}"

            altered = alice.post("/api/documents/uploads/initiate", json=payload).json()
            altered_id = altered["document"]["id"]
            altered_key = altered["fields"]["key"]
            fake.objects[("private-test", altered_key)] = (b"X" * len(content), "text/plain")
            assert alice.post(f"/api/documents/uploads/{altered_id}/complete").status_code == 200
            assert claim_document(db, altered_id)[0] == altered_id
            assert asyncio.run(index_document(db, altered_id, db.get(Document, altered_id).owner_id,
                                              provider=FakeProvider(), storage=storage)) == 0
            assert db.get(Document, altered_id).status == "failed"
            assert db.get(Document, altered_id).error_code == "UploadRejected"
            assert ("private-test", altered_key) not in fake.objects
            assert alice.get(f"/api/documents/{altered_id}/download-url").status_code == 409

            bad = alice.post("/api/documents/uploads/initiate", json=payload).json()
            bad_id = bad["document"]["id"]
            bad_key = bad["fields"]["key"]
            fake.objects[("private-test", bad_key)] = (b"Wrong bytes", "text/plain")
            assert alice.post(f"/api/documents/uploads/{bad_id}/complete").status_code == 409
            assert db.get(Document, bad_id).status == "uploading"
            assert db.get(Document, bad_id).error_code == "UploadRejected"
            assert ("private-test", bad_key) not in fake.objects
            db.get(Document, bad_id).created_at = datetime.now(timezone.utc) - timedelta(hours=2)
            db.commit()
            assert cleanup_abandoned_uploads(db, storage) == 1
            assert db.get(Document, bad_id) is None
    finally:
        app.dependency_overrides.clear()
