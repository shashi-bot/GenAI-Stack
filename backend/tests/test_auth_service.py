import pytest

from app.modules.auth.repository import AuthRepository
from app.modules.auth.service import AuthService, InvalidCredentials, InvalidSession


def test_login_refresh_and_logout_revoke_access(db):
    service = AuthService(AuthRepository(db))
    user = service.register(" Person@Example.com ", "strong-password")
    assert user.email == "person@example.com"

    with pytest.raises(InvalidCredentials):
        service.login(user.email, "wrong-password")

    access, refresh = service.login(user.email, "strong-password")
    assert service.get_user_for_access_token(access).id == user.id

    renewed_access, renewed_refresh = service.refresh(refresh)
    assert renewed_refresh != refresh
    with pytest.raises(InvalidSession):
        service.refresh(refresh)
    assert service.get_user_for_access_token(renewed_access).id == user.id

    service.logout(renewed_refresh)
    with pytest.raises(InvalidSession):
        service.get_user_for_access_token(renewed_access)


def test_registration_rejects_duplicate_email(db):
    service = AuthService(AuthRepository(db))
    service.register("one@example.com", "strong-password")
    with pytest.raises(ValueError, match="already registered"):
        service.register(" ONE@example.com ", "different-password")
