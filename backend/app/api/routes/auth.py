import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from postgrest.exceptions import APIError
from supabase_auth.errors import AuthApiError

from app.core.security import (
    AuthenticatedUser,
    bearer_scheme,
    get_current_user,
)
from app.core.supabase import get_admin_client, get_supabase_client
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    ProfileResponse,
    RegisterRequest,
    UserRole,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


def _profile_role(user_id: str) -> UserRole:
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
        logger.exception("Could not load profile for user %s", user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not load the user profile.",
        ) from exc

    role = result.data.get("role") if result.data else None
    if role == "recruiter":
        return "recruiter"
    if role == "candidate":
        return "candidate"
    logger.error("User %s has no valid profile role", user_id)
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="The user profile is missing a valid role.",
    )


def _auth_response(auth_result: object) -> AuthResponse:
    user = getattr(auth_result, "user", None)
    if user is None or not getattr(user, "id", None):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Supabase did not return an authenticated user.",
        )

    session = getattr(auth_result, "session", None)
    return AuthResponse(
        user=ProfileResponse(
            id=str(user.id),
            email=getattr(user, "email", None),
            role=_profile_role(str(user.id)),
        ),
        access_token=getattr(session, "access_token", None),
        refresh_token=getattr(session, "refresh_token", None),
        expires_in=getattr(session, "expires_in", None),
        token_type=getattr(session, "token_type", None),
    )


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: RegisterRequest) -> AuthResponse:
    client = get_supabase_client()
    try:
        result = client.auth.sign_up(
            {
                "email": str(payload.email),
                "password": payload.password,
                "options": {"data": {"role": payload.role}},
            }
        )
    except AuthApiError as exc:
        logger.warning(
            "Supabase rejected signup (status=%s, code=%s)",
            exc.status,
            exc.code,
        )
        response_status = (
            exc.status
            if 400 <= exc.status < 500
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(
            status_code=response_status,
            detail=exc.message,
        ) from exc

    user = result.user
    if user is None or not user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Supabase did not create a user for this request.",
        )

    try:
        get_admin_client().table("profiles").upsert(
            {"id": str(user.id), "role": payload.role},
            on_conflict="id",
        ).execute()
    except APIError as exc:
        logger.exception("Could not create profile for newly registered user %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The account was created, but its profile could not be saved.",
        ) from exc

    return _auth_response(result)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest) -> AuthResponse:
    client = get_supabase_client()
    try:
        result = client.auth.sign_in_with_password(
            {"email": str(payload.email), "password": payload.password}
        )
    except AuthApiError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        ) from exc
    return _auth_response(result)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> None:
    del user
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        get_admin_client().auth.admin.sign_out(
            credentials.credentials,
            scope="local",
        )
    except AuthApiError as exc:
        logger.warning(
            "Supabase logout failed for user %s (status=%s, code=%s)",
            user.id,
            exc.status,
            exc.code,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase could not end this session.",
        ) from exc


@router.get("/me", response_model=ProfileResponse)
def me(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> ProfileResponse:
    return ProfileResponse(id=user.id, email=user.email, role=user.role)
