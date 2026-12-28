from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user
from app.auth.schemas import (
    LogoutResponse,
    TokenResponse,
    UserLoginRequest,
    UserPublic,
    UserRegisterRequest,
)
from app.auth.security import create_access_token, default_user_store
from app.errors import AppError

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=UserPublic, status_code=201)
def register_user(request: UserRegisterRequest) -> UserPublic:
    return default_user_store.create_user(
        name=request.name,
        email=str(request.email),
        password=request.password,
    )


@router.post("/login", response_model=TokenResponse)
def login_user(request: UserLoginRequest) -> TokenResponse:
    user = default_user_store.authenticate_user(
        email=str(request.email),
        password=request.password,
    )
    if user is None:
        raise AppError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
        )

    token, expires_in, expires_at = create_access_token(user)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        expires_at=expires_at,
        user=user,
    )


@router.get("/me", response_model=UserPublic)
def get_authenticated_user(
    current_user: UserPublic = Depends(get_current_user),
) -> UserPublic:
    return current_user


@router.post("/logout", response_model=LogoutResponse)
def logout_user(
    current_user: UserPublic = Depends(get_current_user),
) -> LogoutResponse:
    # Stateless JWT tokens cannot be invalidated server-side without a revocation store.
    return LogoutResponse(
        message=(
            f"Session closed for {current_user.email}. Discard the access token "
            "on the client; stateless JWT tokens remain valid until expiry."
        ),
        strategy="client_discard",
        token_revoked_server_side=False,
    )
