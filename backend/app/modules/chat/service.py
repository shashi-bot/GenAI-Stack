"""Chat behavior with ownership enforced at the data access boundary."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.modules.chat.models import ChatMessage, ChatSession
from app.modules.chat.repository import ChatRepository
from app.modules.chat.schemas import ChatResponse, ChatSessionCreate
from app.modules.workflows.service import WorkflowService


class ChatService:
    def __init__(self, db: Session, workflow_service: WorkflowService | None = None):
        self.repository = ChatRepository(db)
        self.workflow_service = workflow_service or WorkflowService(db)

    def create_session(self, data: ChatSessionCreate, owner_id: int) -> ChatSession:
        if not self.workflow_service.get_workflow(data.workflow_id, owner_id):
            raise ValueError("Workflow not found")
        return self.repository.save(ChatSession(
            workflow_id=data.workflow_id, owner_id=owner_id,
            session_name=data.session_name or "New chat",
        ))

    def get_session(self, session_id: int, owner_id: int) -> ChatSession | None:
        return self.repository.get_session(session_id, owner_id)

    def get_sessions(self, owner_id: int, workflow_id: int | None = None,
                     skip: int = 0, limit: int = 100) -> list[ChatSession]:
        return self.repository.list_sessions(owner_id, workflow_id, max(skip, 0), min(max(limit, 1), 100))

    def delete_session(self, session_id: int, owner_id: int) -> bool:
        session = self.get_session(session_id, owner_id)
        if not session:
            return False
        self.repository.delete(session)
        return True

    def get_messages(self, session_id: int, owner_id: int, skip: int = 0, limit: int = 100) -> list[ChatMessage]:
        if not self.get_session(session_id, owner_id):
            raise ValueError("Chat session not found")
        return self.repository.list_messages(session_id, max(skip, 0), min(max(limit, 1), 100))

    async def process_message(self, session_id: int, user_message: str, owner_id: int) -> ChatResponse:
        session = self.get_session(session_id, owner_id)
        if not session:
            raise ValueError("Chat session not found")
        if not user_message.strip():
            raise ValueError("Message cannot be empty")
        self.repository.save(ChatMessage(session_id=session_id, message_type="user", content=user_message))
        execution = await self.workflow_service.execute_workflow(session.workflow_id, user_message, owner_id)
        if execution.execution_status != "completed":
            raise RuntimeError("Workflow execution failed")
        result = execution.execution_result or {}
        response = result.get("response") or "No response generated"
        self.repository.save(ChatMessage(
            session_id=session_id, message_type="assistant", content=response,
            metadata_msg={"execution_id": execution.id, "sources": result.get("sources", [])},
        ))
        session.updated_at = datetime.now(timezone.utc)
        self.repository.save(session)
        return ChatResponse(response=response, execution_id=execution.id,
                            sources=result.get("sources", []), metadata_msg=result.get("metadata", {}))
