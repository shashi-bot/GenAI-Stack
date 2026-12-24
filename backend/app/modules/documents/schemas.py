from pydantic import BaseModel, Field, validator
from typing import List, Dict, Any, Optional
from datetime import datetime


class DocumentBase(BaseModel):
    filename: str
    original_filename: str

class DocumentCreate(DocumentBase):
    file_path: str
    file_size: int
    content_type: str
    extracted_text: Optional[str] = None

class DocumentResponse(DocumentBase):
    id: int
    file_size: int
    content_type: str
    created_at: datetime

    class Config:
        from_attributes = True

class DocumentWithText(DocumentResponse):
    extracted_text: Optional[str] = None
