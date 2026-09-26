from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response

from app.config import settings
from app.deps.deps import get_current_user
from app.dto.auth import LoginRequest, RegisterRequest, UserResponse
from app.exceptions import EmailAlreadyInUse, InvalidCredentials, Unauthorized, UserNotFound
from app.models.user import User
from app.services.auth_service import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Auth"])

ACCESS_COOKIE_MAX_AGE = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
REFRESH_COOKIE_MAX_AGE = int(timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS).total_seconds())
_COOKIE_SECURE = settings.ENV == "production"


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        created_at=user.created_at,
    )


def _set_auth_cookies(response: Response, user_id: str) -> None:
    access_token = create_access_token(user_id)
    refresh_token = create_refresh_token(user_id)

    response.set_cookie(
        key="access_token",
        value=access_token,
        max_age=ACCESS_COOKIE_MAX_AGE,
        httponly=True,
        secure=_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        max_age=REFRESH_COOKIE_MAX_AGE,
        httponly=True,
        secure=_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")


@router.post("/register", response_model=UserResponse)
async def register(payload: RegisterRequest, response: Response):
    existing = await User.find_one(User.email == payload.email)
    if existing:
        raise EmailAlreadyInUse()

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
    )
    await user.insert()

    _set_auth_cookies(response, str(user.id))
    return _to_user_response(user)


@router.post("/login", response_model=UserResponse)
async def login(payload: LoginRequest, response: Response):
    user = await User.find_one(User.email == payload.email)
    if not user or not verify_password(payload.password, user.hashed_password):
        raise InvalidCredentials()

    _set_auth_cookies(response, str(user.id))
    return _to_user_response(user)


@router.post("/refresh")
async def refresh(request: Request, response: Response):
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        raise Unauthorized()

    user_id = decode_token(refresh_token, "refresh")

    user = await User.get(user_id)
    if not user:
        raise UserNotFound()

    _set_auth_cookies(response, str(user.id))
    return {"status": "ok"}


@router.post("/logout")
async def logout(response: Response):
    _clear_auth_cookies(response)
    return {"status": "ok"}


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)):
    return _to_user_response(user)
