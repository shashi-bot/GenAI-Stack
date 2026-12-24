from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.chat.models import ChatMessage, ChatSession


class ChatRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_session(self, session_id: int, owner_id: int) -> ChatSession | None:
        return self.db.scalar(select(ChatSession).where(
            ChatSession.id == session_id, ChatSession.owner_id == owner_id
        ))

    def list_sessions(self, owner_id: int, workflow_id: int | None, skip: int, limit: int) -> list[ChatSession]:
        query = select(ChatSession).where(ChatSession.owner_id == owner_id)
        if workflow_id is not None:
            query = query.where(ChatSession.workflow_id == workflow_id)
        return list(self.db.scalars(query.order_by(ChatSession.id.desc()).offset(skip).limit(limit)))

    def list_messages(self, session_id: int, skip: int, limit: int) -> list[ChatMessage]:
        return list(self.db.scalars(select(ChatMessage).where(
            ChatMessage.session_id == session_id
        ).order_by(ChatMessage.id).offset(skip).limit(limit)))

    def save(self, item):
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    def delete(self, item) -> None:
        self.db.delete(item)
        self.db.commit()
