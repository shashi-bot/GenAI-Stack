"""Registration, login and session lifecycle, independent of HTTP cookies."""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import uuid

from jose import JWTError, jwt

from app.core.config import settings
from app.modules.auth.models import User, UserSession
from app.modules.auth.password import hash_password, verify_password
from app.modules.auth.repository import AuthRepository
from app.modules.auth.token import create_access_token


class InvalidCredentials(ValueError):
    pass


class InvalidSession(ValueError):
    pass


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(self, repository: AuthRepository):
        self.repository = repository

    def register(self, email: str, password: str, full_name: str | None = None) -> User:
        email = email.strip().lower()
        if not email or "@" not in email:
            raise ValueError("A valid email is required")
        if self.repository.get_user_by_email(email):
            raise ValueError("Email already registered")
        return self.repository.add_user(
            User(email=email, password_hash=hash_password(password), full_name=full_name)
        )

    def login(self, email: str, password: str) -> tuple[str, str]:
        user = self.repository.get_user_by_email(email.strip().lower())
        if not user or not verify_password(password, user.password_hash):
            raise InvalidCredentials("Invalid credentials")
        refresh_token = secrets.token_urlsafe(48)
        session = UserSession(
            id=str(uuid.uuid4()),
            user_id=user.id,
            refresh_token_hash=_hash_token(refresh_token),
            is_active=True,
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
        )
        access_token = create_access_token(user.id, session.id)
        self.repository.save_session(session)
        return access_token, refresh_token

    def refresh(self, refresh_token: str | None) -> tuple[str, str]:
        if not refresh_token:
            raise InvalidSession("Invalid or expired session")
        session = self.repository.get_session_by_refresh_hash(_hash_token(refresh_token))
        if not session or not session.is_active or _utc(session.expires_at) <= datetime.now(timezone.utc):
            raise InvalidSession("Invalid or expired session")
        new_refresh_token = secrets.token_urlsafe(48)
        session.refresh_token_hash = _hash_token(new_refresh_token)
        access_token = create_access_token(session.user_id, session.id)
        self.repository.save_session(session)
        return access_token, new_refresh_token

    def logout(self, refresh_token: str | None) -> None:
        if not refresh_token:
            return
        session = self.repository.get_session_by_refresh_hash(_hash_token(refresh_token))
        if session:
            session.is_active = False
            self.repository.save_session(session)

    def get_user_for_access_token(self, token: str) -> User:
        if not settings.secret_key:
            raise RuntimeError("SECRET_KEY must be configured")
        try:
            payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
            if payload.get("type") != "access":
                raise InvalidSession("Invalid authentication credentials")
            user_id = int(payload["sub"])
            session_id = str(payload["sid"])
        except (JWTError, KeyError, TypeError, ValueError) as exc:
            raise InvalidSession("Invalid authentication credentials") from exc
        session = self.repository.get_session(session_id)
        if (not session or not session.is_active or session.user_id != user_id
                or _utc(session.expires_at) <= datetime.now(timezone.utc)):
            raise InvalidSession("Invalid authentication credentials")
        user = self.repository.get_user(user_id)
        if not user:
            raise InvalidSession("Invalid authentication credentials")
        return user
