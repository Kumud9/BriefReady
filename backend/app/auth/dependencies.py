from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.schemas import UserPublic
from app.auth.security import decode_access_token, default_user_store
from app.errors import AppError

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> UserPublic:
    """Strictly require and validate a JWT Bearer token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            status_code=401,
            code="AUTH_REQUIRED",
            message="Authentication credentials were not provided.",
        )

    payload = decode_access_token(credentials.credentials)
    user = default_user_store.get_user_by_id(str(payload["sub"]))
    if user is None:
        raise AppError(
            status_code=401,
            code="INVALID_TOKEN",
            message="Authentication token is invalid or account no longer exists.",
        )
    return user


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> UserPublic | None:
    """Return authenticated UserPublic if Bearer header is present, or None for guests.

    If an Authorization header is supplied but invalid or expired, raise 401 rather than
    silently downgrading to guest access.
    """
    if credentials is None:
        return None
    if credentials.scheme.lower() != "bearer":
        raise AppError(
            status_code=401,
            code="INVALID_TOKEN",
            message="Authorization header must use Bearer authentication.",
        )

    payload = decode_access_token(credentials.credentials)
    user = default_user_store.get_user_by_id(str(payload["sub"]))
    if user is None:
        raise AppError(
            status_code=401,
            code="INVALID_TOKEN",
            message="Authentication token is invalid or account no longer exists.",
        )
    return user
