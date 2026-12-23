from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import JWTError, jwt
from jose.utils import base64url_encode
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import security
from app.config import Settings
from app.database import Base
from app.models.core import Role, User


def _token_and_jwks(issuer: str, role: str = "authenticated") -> tuple[str, dict]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key().public_numbers()
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": "4c7da1dd-45a1-44d2-a02e-36c467ec18ad",
            "email": "roster@example.com",
            "role": role,
            "aud": "authenticated",
            "iss": issuer,
            "iat": now,
            "exp": now + timedelta(minutes=10),
        },
        private_pem,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    jwks = {
        "keys": [
            {
                "kid": "test-key",
                "kty": "RSA",
                "alg": "RS256",
                "use": "sig",
                "n": base64url_encode(
                    public_key.n.to_bytes((public_key.n.bit_length() + 7) // 8, "big")
                ).decode(),
                "e": base64url_encode(
                    public_key.e.to_bytes((public_key.e.bit_length() + 7) // 8, "big")
                ).decode(),
            }
        ]
    }
    return token, jwks


def _enable_supabase_auth(monkeypatch, jwks: dict):
    settings = Settings(
        supabase_auth_enabled=True,
        supabase_url="https://project.supabase.co",
        supabase_publishable_key="test-publishable-key",
        supabase_jwks_url="https://project.supabase.co/auth/v1/.well-known/jwks.json",
    )
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    monkeypatch.setattr(security, "_load_jwks", lambda _url, _epoch: jwks)
    return settings


def test_supabase_token_is_verified_with_configured_jwks(monkeypatch):
    issuer = "https://project.supabase.co/auth/v1"
    token, jwks = _token_and_jwks(issuer)
    _enable_supabase_auth(monkeypatch, jwks)

    claims = security.verify_supabase_token(token)

    assert claims["email"] == "roster@example.com"
    assert claims["role"] == "authenticated"


def test_supabase_token_rejects_unexpected_issuer_and_role(monkeypatch):
    configured_issuer = "https://project.supabase.co/auth/v1"
    _enable_supabase_auth(monkeypatch, _token_and_jwks(configured_issuer)[1])

    wrong_issuer_token, wrong_issuer_jwks = _token_and_jwks(
        "https://other-project.supabase.co/auth/v1"
    )
    monkeypatch.setattr(security, "_load_jwks", lambda _url, _epoch: wrong_issuer_jwks)
    with pytest.raises(JWTError):
        security.verify_supabase_token(wrong_issuer_token)

    wrong_role_token, wrong_role_jwks = _token_and_jwks(configured_issuer, role="service_role")
    monkeypatch.setattr(security, "_load_jwks", lambda _url, _epoch: wrong_role_jwks)
    with pytest.raises(JWTError):
        security.verify_supabase_token(wrong_role_token)


def test_enabling_supabase_auth_requires_runtime_configuration():
    with pytest.raises(ValidationError, match="SUPABASE_JWKS_URL"):
        Settings(supabase_auth_enabled=True)


def test_supabase_login_uses_the_linked_application_role(monkeypatch):
    from app.routers import auth

    settings = Settings(
        supabase_auth_enabled=True,
        supabase_url="https://project.supabase.co",
        supabase_publishable_key="test-publishable-key",
        supabase_jwks_url="https://project.supabase.co/auth/v1/.well-known/jwks.json",
    )
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr(
        auth,
        "_request_supabase_session",
        lambda _grant_type, _credentials: {
            "access_token": "verified-supabase-token",
            "refresh_token": "rotating-refresh-token",
            "expires_in": 3600,
        },
    )
    monkeypatch.setattr(
        auth,
        "verify_supabase_token",
        lambda _token: {"email": "roster@example.com"},
    )

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            db.add(User(
                email="roster@example.com",
                password_hash="unused-by-supabase-auth",
                role=Role.operations_manager,
                is_active=True,
            ))
            db.commit()

            result = auth.login(
                auth.LoginRequest(email="roster@example.com", password="supabase-password"),
                db,
            )

        assert result.access_token == "verified-supabase-token"
        assert result.refresh_token == "rotating-refresh-token"
        assert result.role == "operations_manager"
    finally:
        engine.dispose()
