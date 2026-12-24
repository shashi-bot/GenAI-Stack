from pydantic import BaseModel, Field, validator
from typing import List, Dict, Any, Optional
from datetime import datetime


class ChatSessionCreate(BaseModel):
    workflow_id: int
    session_name: Optional[str] = None

class ChatSessionResponse(BaseModel):
    id: int
    workflow_id: int
    session_name: Optional[str] = None
    created_at: datetime
    owner_id: int
    class Config:
        from_attributes = True

class ChatMessageCreate(BaseModel):
    message_type: str = Field(..., pattern="^(user|assistant|system)$")
    content: str
    metadata_msg: Optional[Dict[str, Any]] = None

class ChatMessageResponse(BaseModel):
    id: int
    message_type: str
    content: str
    metadata_msg: Optional[Dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True

class ChatRequest(BaseModel):
    message: str

class ChatResponse(BaseModel):
    response: str
    execution_id: Optional[int] = None
    sources: Optional[List[Dict[str, Any]]] = None
    metadata_msg: Optional[Dict[str, Any]] = None
