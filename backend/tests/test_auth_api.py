from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError

from app.api.routes import auth
from app.core.security import AuthenticatedUser, get_current_user


def build_auth_client() -> tuple[TestClient, AuthenticatedUser]:
    user = AuthenticatedUser(
        id="349e8400-e29b-41d4-a716-446655440020",
        email="candidate@example.com",
        role="candidate",
    )
    app = FastAPI()
    app.include_router(auth.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app), user


def test_logout_revokes_the_current_access_token(monkeypatch) -> None:
    sign_out = Mock()
    admin_client = SimpleNamespace(
        auth=SimpleNamespace(admin=SimpleNamespace(sign_out=sign_out))
    )
    monkeypatch.setattr(auth, "get_admin_client", lambda: admin_client)
    client, _ = build_auth_client()

    response = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": "Bearer user-access-token"},
    )

    assert response.status_code == 204
    sign_out.assert_called_once_with("user-access-token", scope="local")


def test_signup_exposes_supabase_rejection_and_logs_error_code(monkeypatch, caplog) -> None:
    def reject_signup(_credentials):
        raise AuthApiError("User already registered", 400, "user_already_exists")

    public_client = SimpleNamespace(
        auth=SimpleNamespace(sign_up=reject_signup)
    )
    monkeypatch.setattr(auth, "get_supabase_client", lambda: public_client)
    client, _ = build_auth_client()

    response = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "candidate@example.com",
            "password": "valid-password",
            "role": "candidate",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "User already registered"
    assert "user_already_exists" in caplog.text


def test_signup_preserves_supabase_method_not_allowed_status(monkeypatch) -> None:
    def reject_signup(_credentials):
        raise AuthApiError("Method Not Allowed", 405, None)

    public_client = SimpleNamespace(
        auth=SimpleNamespace(sign_up=reject_signup)
    )
    monkeypatch.setattr(auth, "get_supabase_client", lambda: public_client)
    client, _ = build_auth_client()

    response = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "candidate@example.com",
            "password": "valid-password",
            "role": "candidate",
        },
    )

    assert response.status_code == 405
    assert response.json()["detail"] == "Method Not Allowed"
