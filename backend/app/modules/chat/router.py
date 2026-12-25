"""Chat endpoints with document selection and source-backed answers."""

import json
import logging
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.db import SessionLocal, get_db
from app.integrations.gemini import ModelUnavailable
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.chat.schemas import ChatCreate, ChatDocumentsUpdate, ChatMessageResponse, ChatRequest, ChatResponse, ChatSessionResponse
from app.modules.chat.service import ChatService

router = APIRouter()
logger = logging.getLogger(__name__)


def _view(session) -> ChatSessionResponse:
    return ChatSessionResponse(id=session.id, title=session.title,
                               document_ids=[doc.id for doc in session.documents], created_at=session.created_at)


@router.post("/sessions", response_model=ChatSessionResponse, status_code=201)
def create_session(payload: ChatCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return _view(ChatService(db).create_session(user.id, payload.title, payload.document_ids))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/sessions", response_model=list[ChatSessionResponse])
def list_sessions(skip: int = 0, limit: int = 100, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    return [_view(item) for item in ChatService(db).list_sessions(user.id, skip, limit)]


@router.get("/sessions/{session_id}", response_model=ChatSessionResponse)
def get_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    session = ChatService(db).get_session(session_id, user.id)
    if not session:
        raise HTTPException(404, "Chat not found")
    return _view(session)


@router.put("/sessions/{session_id}/documents", response_model=ChatSessionResponse)
def select_documents(session_id: int, payload: ChatDocumentsUpdate,
                     db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        session = ChatService(db).select_documents(session_id, user.id, payload.document_ids)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not session:
        raise HTTPException(404, "Chat not found")
    return _view(session)


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not ChatService(db).delete_session(session_id, user.id):
        raise HTTPException(404, "Chat not found")


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageResponse])
def get_messages(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return ChatService(db).get_messages(session_id, user.id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/sessions/{session_id}/messages", response_model=ChatResponse)
async def send_message(session_id: int, payload: ChatRequest, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    try:
        return ChatResponse(message=await ChatService(db).send_message(session_id, user.id, payload.message))
    except ValueError as exc:
        raise HTTPException(404 if str(exc) == "Chat not found" else 400, str(exc)) from exc
    except ModelUnavailable as exc:
        raise HTTPException(503, "Model service is unavailable") from exc


@router.post("/sessions/{session_id}/messages/stream")
async def stream_message(session_id: int, payload: ChatRequest, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)):
    if not ChatService(db).get_session(session_id, user.id):
        raise HTTPException(404, "Chat not found")

    async def events():
        with SessionLocal() as stream_db:
            try:
                async for kind, value in ChatService(stream_db).stream_message(session_id, user.id, payload.message):
                    event = ({"type": "delta", "text": value} if kind == "delta" else
                             {"type": "done", "message": ChatMessageResponse.model_validate(value).model_dump(mode="json")})
                    yield json.dumps(event) + "\n"
            except Exception:
                logger.exception("chat_stream_failed", extra={"session_id": session_id})
                yield json.dumps({"type": "error", "message": "Could not complete the answer."}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
