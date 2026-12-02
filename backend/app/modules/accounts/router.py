from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response, status

from app.core.config import settings
from app.core.db import DbSession
from app.modules.accounts import security, service
from app.modules.accounts.deps import CurrentUser
from app.modules.accounts.models import User
from app.modules.accounts.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserRead,
)

router = APIRouter(prefix="/auth", tags=["auth"])

_BAD_CREDENTIALS = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
_BAD_REFRESH = HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        settings.refresh_cookie_name,
        token,
        max_age=settings.refresh_token_days * 86400,
        path=settings.refresh_cookie_path,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(settings.refresh_cookie_name, path=settings.refresh_cookie_path)


def _token_response(user: User) -> TokenResponse:
    access, expires_in = security.create_access_token(user.id)
    return TokenResponse(access_token=access, expires_in=expires_in, user=UserRead.model_validate(user))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, response: Response, db: DbSession):
    try:
        user = service.register(db, data.email, data.password, data.full_name)
    except service.EmailTakenError:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists") from None
    _set_refresh_cookie(response, service.issue_refresh_token(db, user))
    return _token_response(user)


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, response: Response, db: DbSession):
    try:
        user = service.authenticate(db, data.email, data.password)
    except service.InvalidCredentialsError:
        raise _BAD_CREDENTIALS from None
    except service.AccountLockedError:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed attempts. Try again later."
        ) from None
    _set_refresh_cookie(response, service.issue_refresh_token(db, user))
    return _token_response(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    response: Response,
    db: DbSession,
    refresh_token: Annotated[str | None, Cookie(alias=settings.refresh_cookie_name)] = None,
):
    if not refresh_token:
        raise _BAD_REFRESH
    try:
        user, new_token = service.rotate_refresh_token(db, refresh_token)
    except service.InvalidRefreshTokenError:
        _clear_refresh_cookie(response)
        raise _BAD_REFRESH from None
    _set_refresh_cookie(response, new_token)
    return _token_response(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: DbSession,
    refresh_token: Annotated[str | None, Cookie(alias=settings.refresh_cookie_name)] = None,
):
    if refresh_token:
        service.revoke_refresh_token(db, refresh_token)
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserRead)
def me(user: CurrentUser):
    return user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(data: ChangePasswordRequest, user: CurrentUser, db: DbSession, response: Response):
    try:
        service.change_password(db, user, data.current_password, data.new_password)
    except service.InvalidCredentialsError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect") from None
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
