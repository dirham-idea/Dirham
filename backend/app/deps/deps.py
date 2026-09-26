from fastapi import Request

from app.exceptions import Unauthorized, UserNotFound
from app.models.user import User
from app.services.auth_service import decode_token


async def get_current_user(request: Request) -> User:
    token = request.cookies.get("access_token")
    if not token:
        raise Unauthorized()

    user_id = decode_token(token, "access")

    user = await User.get(user_id)
    if not user:
        raise UserNotFound()

    return user
