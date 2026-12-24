from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ChatCreate(BaseModel):
    title: str = Field(default="New chat", min_length=1, max_length=200)
    document_ids: list[int] = Field(min_length=1)


class ChatDocumentsUpdate(BaseModel):
    document_ids: list[int] = Field(min_length=1)


class ChatSessionResponse(BaseModel):
    id: int
    title: str
    document_ids: list[int]
    created_at: datetime


class Citation(BaseModel):
    source_id: str
    chunk_id: int
    document_id: int
    document_name: str
    page_number: int | None
    snippet: str


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    citations: list[Citation]
    model_name: str | None = None
    latency_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    created_at: datetime


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    message: ChatMessageResponse
