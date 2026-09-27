"""Short-lived identity tokens for the MCP bridge (FR-AI-10, #62).

Hermes runs as its own process and is never trusted with unscoped data —
our backend mints one of these per chat turn, sends it to Hermes as a
request header, and Hermes (configured with `identity_header` in its own
config.yaml) copies that same header onto every MCP tool call it makes
back to our bridge. The bridge re-verifies it on every single call, the
same way `require_contract_role` gates the REST API.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from pydantic import BaseModel

from app.config import settings
from app.exceptions import InvalidToken, TokenExpired

TOKEN_TYPE = "mcp_identity"

# Long enough to cover every tool call in one chat turn (a multi-step agent
# loop can take a while), short enough that a token leaked into a log or a
# proxy has a small blast radius.
IDENTITY_TOKEN_TTL_SECONDS = 300


class McpIdentity(BaseModel):
    user_id: str
    email: str
    # Set when the chat session was deep-linked to one contract
    # ("Ask about this contract") — advisory only, never itself a grant of
    # access. Every tool call still re-checks the caller's real role on
    # whatever contract_id it's asked to read.
    contract_id: Optional[str] = None


def mint_identity_token(user_id: str, email: str, contract_id: Optional[str] = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "contract_id": contract_id,
        "type": TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(seconds=IDENTITY_TOKEN_TTL_SECONDS),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def verify_identity_token(token: str) -> McpIdentity:
    """Raises TokenExpired/InvalidToken (app.exceptions) rather than ever
    returning a partial/guessed identity."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise TokenExpired()
    except JWTError:
        raise InvalidToken()

    if payload.get("type") != TOKEN_TYPE:
        raise InvalidToken()

    user_id = payload.get("sub")
    email = payload.get("email")
    if not user_id or not email:
        raise InvalidToken()

    return McpIdentity(user_id=user_id, email=email, contract_id=payload.get("contract_id"))
