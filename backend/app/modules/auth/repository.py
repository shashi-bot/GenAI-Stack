"""Persistence operations for users and revocable sessions."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import User, UserSession


class AuthRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_user_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email))

    def get_user(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def add_user(self, user: User) -> User:
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def get_session(self, session_id: str) -> UserSession | None:
        return self.db.get(UserSession, session_id)

    def get_session_by_refresh_hash(self, token_hash: str) -> UserSession | None:
        return self.db.scalar(select(UserSession).where(UserSession.refresh_token_hash == token_hash))

    def save_session(self, session: UserSession) -> UserSession:
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session
