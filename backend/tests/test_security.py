from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jwt import InvalidTokenError

from app.core.config import Settings
from app.core.security import _decode_access_token, get_current_user


def make_settings(secret: str) -> Settings:
    return Settings(
        supabase_url="https://project.supabase.co",
        supabase_anon_key="anon",
        supabase_service_role_key="service",
        supabase_jwt_secret=secret,
    )


def test_decode_access_token_verifies_signature_and_claims() -> None:
    settings = make_settings("test-secret-that-is-at-least-32-bytes")
    token = jwt.encode(
        {
            "sub": "user-123",
            "iss": "https://project.supabase.co/auth/v1",
            "aud": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        "test-secret-that-is-at-least-32-bytes",
        algorithm="HS256",
    )

    claims = _decode_access_token(token, settings)

    assert claims["sub"] == "user-123"


def test_decode_access_token_rejects_bad_signature() -> None:
    settings = make_settings("test-secret-that-is-at-least-32-bytes")
    token = jwt.encode(
        {
            "sub": "user-123",
            "iss": "https://project.supabase.co/auth/v1",
            "aud": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        "wrong-secret-that-is-also-at-least-32-bytes",
        algorithm="HS256",
    )

    with pytest.raises(InvalidTokenError):
        _decode_access_token(token, settings)


def test_current_user_role_comes_from_profile_not_token(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.core.security as security

    class ProfileQuery:
        def select(self, *_: str) -> "ProfileQuery":
            return self

        def eq(self, *_: str) -> "ProfileQuery":
            return self

        def maybe_single(self) -> "ProfileQuery":
            return self

        def execute(self) -> SimpleNamespace:
            return SimpleNamespace(data={"role": "recruiter"})

    admin_client = Mock()
    admin_client.table.return_value = ProfileQuery()
    monkeypatch.setattr(security, "get_admin_client", lambda: admin_client)
    monkeypatch.setattr(
        security,
        "_decode_access_token",
        lambda *_: {
            "sub": "user-123",
            "email": "recruiter@example.com",
            "role": "candidate",
        },
    )

    user = get_current_user(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials="signed-token"),
        make_settings("test-secret-that-is-at-least-32-bytes"),
    )

    assert user.id == "user-123"
    assert user.role == "recruiter"


def test_current_user_rejects_missing_bearer_token() -> None:
    with pytest.raises(HTTPException) as error:
        get_current_user(None, make_settings("test-secret-that-is-at-least-32-bytes"))

    assert error.value.status_code == 401
