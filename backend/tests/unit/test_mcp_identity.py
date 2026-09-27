"""mcp_identity token mint/verify/expiry (#62)."""
from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt

from app.config import settings
from app.exceptions import InvalidToken, TokenExpired
from app.services.mcp_identity import TOKEN_TYPE, mint_identity_token, verify_identity_token


def test_mint_then_verify_roundtrips_identity():
    token = mint_identity_token("user-1", "a@b.com", contract_id="contract-1")
    identity = verify_identity_token(token)
    assert identity.user_id == "user-1"
    assert identity.email == "a@b.com"
    assert identity.contract_id == "contract-1"


def test_contract_id_defaults_to_none():
    token = mint_identity_token("user-1", "a@b.com")
    identity = verify_identity_token(token)
    assert identity.contract_id is None


def test_expired_token_is_rejected():
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "user-1",
        "email": "a@b.com",
        "contract_id": None,
        "type": TOKEN_TYPE,
        "iat": now - timedelta(seconds=600),
        "exp": now - timedelta(seconds=1),
    }
    stale = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    with pytest.raises(TokenExpired):
        verify_identity_token(stale)


def test_forged_signature_is_rejected():
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "user-1",
        "email": "a@b.com",
        "contract_id": None,
        "type": TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(seconds=60),
    }
    forged = jwt.encode(payload, "not-the-real-secret", algorithm=settings.JWT_ALGORITHM)
    with pytest.raises(InvalidToken):
        verify_identity_token(forged)


def test_wrong_token_type_is_rejected():
    """A regular access/refresh token (auth_service.py) must never work here."""
    from app.services.auth_service import create_access_token

    with pytest.raises(InvalidToken):
        verify_identity_token(create_access_token("user-1"))


def test_token_missing_required_claims_is_rejected():
    now = datetime.now(timezone.utc)
    payload = {"type": TOKEN_TYPE, "iat": now, "exp": now + timedelta(seconds=60)}
    incomplete = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    with pytest.raises(InvalidToken):
        verify_identity_token(incomplete)
