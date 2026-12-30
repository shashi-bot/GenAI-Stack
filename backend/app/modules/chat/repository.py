from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.chat.models import ChatMessage, ChatSession


class ChatRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_session(self, session_id: int, owner_id: int) -> ChatSession | None:
        return self.db.scalar(select(ChatSession).options(selectinload(ChatSession.documents)).where(
            ChatSession.id == session_id, ChatSession.owner_id == owner_id
        ))

    def list_sessions(self, owner_id: int, skip: int = 0, limit: int = 100) -> list[ChatSession]:
        return list(self.db.scalars(select(ChatSession).options(selectinload(ChatSession.documents)).where(
            ChatSession.owner_id == owner_id
        ).order_by(ChatSession.id.desc()).offset(max(skip, 0)).limit(min(max(limit, 1), 100))))

    def list_messages(self, session_id: int, limit: int = 100) -> list[ChatMessage]:
        return list(self.db.scalars(select(ChatMessage).where(ChatMessage.session_id == session_id)
                                    .order_by(ChatMessage.id).limit(min(max(limit, 1), 200))))

    def save(self, item):
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    def delete(self, item) -> None:
        self.db.delete(item)
        self.db.commit()
