from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    file_size: int
    content_type: str
    status: str
    error_code: str | None = None
    page_count: int | None = None
    attempts: int
    created_at: datetime
    indexed_at: datetime | None = None


class UploadInitiate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str
    file_size: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class UploadInstructions(BaseModel):
    document: DocumentResponse
    upload_url: str
    fields: dict[str, str]
