import pytest

from app.integrations.storage import LocalStorage, S3Storage


def test_local_storage_is_private_to_root(tmp_path):
    storage = LocalStorage(tmp_path)
    storage.put("user-1/guide.txt", b"a guide", "text/plain")
    with storage.materialize("user-1/guide.txt") as path:
        assert path.read_bytes() == b"a guide"
    with pytest.raises(ValueError, match="Invalid storage key"):
        storage.put("../escape.txt", b"bad", "text/plain")
    storage.delete("user-1/guide.txt")
    with storage.materialize("user-1/guide.txt") as path:
        assert not path.exists()


class FakeS3:
    def __init__(self):
        self.objects = {}

    def upload_fileobj(self, file, bucket, key, ExtraArgs):
        assert ExtraArgs["ServerSideEncryption"] == "AES256"
        self.objects[(bucket, key)] = file.read()

    def download_file(self, bucket, key, filename):
        with open(filename, "wb") as target:
            target.write(self.objects[(bucket, key)])

    def delete_object(self, Bucket, Key):
        del self.objects[(Bucket, Key)]


def test_s3_storage_uses_private_object_key_without_aws_calls():
    client = FakeS3()
    storage = S3Storage("private-fixtures", "ap-south-1", client)
    storage.put("user-1/guide.txt", b"a guide", "text/plain")
    with storage.materialize("user-1/guide.txt") as path:
        assert path.read_bytes() == b"a guide"
    storage.delete("user-1/guide.txt")
    assert client.objects == {}
