from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import Token, UserCreate, UserLogin, UserResponse
from app.modules.auth.service import AuthService, InvalidCredentials, InvalidSession

router = APIRouter(prefix="/api/auth", tags=["auth"])
COOKIE_NAME = "genai_refresh"


def _set_refresh_cookie(response: Response, value: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=value,
        max_age=settings.refresh_token_expire_days * 86400,
        path="/api/auth",
        domain=settings.cookie_domain,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )


@router.post("/register", status_code=201, response_model=UserResponse)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    try:
        return AuthService(AuthRepository(db)).register(payload.email, payload.password, payload.full_name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/login", response_model=Token)
def login(payload: UserLogin, response: Response, db: Session = Depends(get_db)):
    try:
        access_token, refresh_token = AuthService(AuthRepository(db)).login(payload.email, payload.password)
    except InvalidCredentials as exc:
        raise HTTPException(401, str(exc)) from exc
    _set_refresh_cookie(response, refresh_token)
    return Token(access_token=access_token)


@router.post("/refresh", response_model=Token)
def refresh(response: Response, refresh_token: str | None = Cookie(None, alias=COOKIE_NAME), db: Session = Depends(get_db)):
    try:
        access_token, new_refresh_token = AuthService(AuthRepository(db)).refresh(refresh_token)
    except InvalidSession as exc:
        raise HTTPException(401, str(exc)) from exc
    _set_refresh_cookie(response, new_refresh_token)
    return Token(access_token=access_token)


@router.post("/logout", status_code=204)
def logout(response: Response, refresh_token: str | None = Cookie(None, alias=COOKIE_NAME), db: Session = Depends(get_db)):
    AuthService(AuthRepository(db)).logout(refresh_token)
    response.delete_cookie(COOKIE_NAME, path="/api/auth", domain=settings.cookie_domain)


@router.get("/me", response_model=UserResponse)
def get_user_profile(current_user: User = Depends(get_current_user)):
    return current_user
