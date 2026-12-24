"""Authenticated chat endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.chat.schemas import ChatMessageResponse, ChatRequest, ChatResponse, ChatSessionCreate, ChatSessionResponse
from app.modules.chat.service import ChatService
from app.modules.workflows.service import WorkflowService

router = APIRouter()


@router.post("/sessions", response_model=ChatSessionResponse, status_code=201)
def create_session(payload: ChatSessionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return ChatService(db).create_session(payload, user.id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/sessions", response_model=list[ChatSessionResponse])
def list_sessions(workflow_id: int | None = None, skip: int = 0, limit: int = 100,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ChatService(db).get_sessions(user.id, workflow_id, skip, limit)


@router.get("/sessions/{session_id}", response_model=ChatSessionResponse)
def get_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    session = ChatService(db).get_session(session_id, user.id)
    if not session:
        raise HTTPException(404, "Chat session not found")
    return session


@router.delete("/sessions/{session_id}")
def delete_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not ChatService(db).delete_session(session_id, user.id):
        raise HTTPException(404, "Chat session not found")
    return {"message": "Chat session deleted"}


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageResponse])
def get_messages(session_id: int, skip: int = 0, limit: int = 100,
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        return ChatService(db).get_messages(session_id, user.id, skip, limit)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/sessions/{session_id}/messages", response_model=ChatResponse)
async def send_message(session_id: int, payload: ChatRequest, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    try:
        return await ChatService(db).process_message(session_id, payload.message, user.id)
    except ValueError as exc:
        raise HTTPException(404 if str(exc) == "Chat session not found" else 400, str(exc)) from exc


@router.post("/quick-chat", response_model=ChatResponse)
async def quick_chat(workflow_id: int, message: str, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    try:
        execution = await WorkflowService(db).execute_workflow(workflow_id, message, user.id)
    except ValueError as exc:
        raise HTTPException(404 if str(exc) == "Workflow not found" else 400, str(exc)) from exc
    if execution.execution_status != "completed":
        raise HTTPException(502, "Workflow execution failed")
    result = execution.execution_result or {}
    return ChatResponse(response=result.get("response", ""), execution_id=execution.id,
                        sources=result.get("sources", []), metadata_msg=result.get("metadata", {}))
