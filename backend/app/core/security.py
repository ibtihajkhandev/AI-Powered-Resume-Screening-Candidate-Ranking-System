import logging
from dataclasses import dataclass
from typing import Annotated, Literal

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import (
    InvalidTokenError,
    PyJWKClient,
    PyJWKClientConnectionError,
    PyJWKClientError,
)
from postgrest.exceptions import APIError

from app.core.config import Settings, get_settings
from app.core.supabase import get_admin_client

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)
ASYMMETRIC_ALGORITHMS = ["ES256", "RS256", "EdDSA"]


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str | None
    role: Literal["recruiter", "candidate"]


def _decode_access_token(token: str, settings: Settings) -> dict[str, object]:
    issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1"
    if settings.supabase_jwt_secret:
        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
            issuer=issuer,
            options={"require": ["exp", "sub", "iss", "aud"]},
        )

    jwks_client = PyJWKClient(f"{issuer}/.well-known/jwks.json")
    signing_key = jwks_client.get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=ASYMMETRIC_ALGORITHMS,
        audience="authenticated",
        issuer=issuer,
        options={"require": ["exp", "sub", "iss", "aud"]},
    )


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedUser:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="A valid bearer token is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized

    try:
        claims = _decode_access_token(credentials.credentials, settings)
    except InvalidTokenError as exc:
        raise unauthorized from exc
    except PyJWKClientConnectionError as exc:
        logger.exception("Could not retrieve Supabase signing keys")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is temporarily unavailable.",
        ) from exc
    except PyJWKClientError as exc:
        raise unauthorized from exc

    user_id = claims.get("sub")
    if not isinstance(user_id, str):
        raise unauthorized

    try:
        result = (
            get_admin_client()
            .table("profiles")
            .select("role")
            .eq("id", user_id)
            .maybe_single()
            .execute()
        )
    except APIError as exc:
        logger.exception("Could not load profile for authenticated user %s", user_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="User profile verification is temporarily unavailable.",
        ) from exc

    role_value = result.data.get("role") if result.data else None
    if role_value == "recruiter":
        role: Literal["recruiter", "candidate"] = "recruiter"
    elif role_value == "candidate":
        role = "candidate"
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A valid user profile is required.",
        )

    email = claims.get("email")
    return AuthenticatedUser(
        id=user_id,
        email=email if isinstance(email, str) else None,
        role=role,
    )


def require_recruiter(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AuthenticatedUser:
    if user.role != "recruiter":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is only available to recruiters.",
        )
    return user


def require_candidate(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AuthenticatedUser:
    if user.role != "candidate":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Interview practice is only available to candidates.",
        )
    return user
