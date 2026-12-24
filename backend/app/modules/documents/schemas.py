from datetime import datetime

from pydantic import BaseModel, ConfigDict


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
