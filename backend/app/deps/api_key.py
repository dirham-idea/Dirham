from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.exceptions import Unauthorized
from app.models.integrations import Integration
from app.services.integrations.api_key import find_by_key

_bearer = HTTPBearer(auto_error=False)


async def require_api_key(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Integration:
    """Machine callers: `Authorization: Bearer drh_…`. The org always comes
    from the key, never from the request."""
    integration = await find_by_key(credentials.credentials) if credentials else None
    if not integration:
        raise Unauthorized("Missing or invalid API key")
    return integration
