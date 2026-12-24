"""Short lived access tokens; refresh credentials live in database sessions."""

from datetime import datetime, timedelta, timezone

from jose import jwt

from app.core.config import settings


def create_access_token(user_id: int, session_id: str) -> str:
    if not settings.secret_key:
        raise RuntimeError("SECRET_KEY must be configured to issue access tokens")
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    return jwt.encode(
        {"sub": str(user_id), "sid": session_id, "exp": expires_at, "type": "access"},
        settings.secret_key,
        algorithm=settings.algorithm,
    )
