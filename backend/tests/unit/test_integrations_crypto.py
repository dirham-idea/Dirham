"""Webhook signing + credential encryption (#20, FR-INT-01/04): pure logic,
no database, no LLM."""
from app.services.integrations.crypto import decrypt, encrypt
from app.services.integrations.webhook import sign_payload


def test_encrypt_decrypt_roundtrip():
    assert decrypt(encrypt("super-secret-token")) == "super-secret-token"


def test_encrypted_value_is_not_the_plaintext():
    ciphertext = encrypt("super-secret-token")
    assert ciphertext != "super-secret-token"
    assert "super-secret-token" not in ciphertext


def test_sign_payload_is_deterministic_and_secret_sensitive():
    body = b'{"event": "contract.approved"}'
    assert sign_payload("secret-a", body) == sign_payload("secret-a", body)
    assert sign_payload("secret-a", body) != sign_payload("secret-b", body)


def test_sign_payload_is_body_sensitive():
    secret = "secret-a"
    assert sign_payload(secret, b"one") != sign_payload(secret, b"two")
