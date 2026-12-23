from datetime import datetime, timedelta, timezone
from functools import lru_cache
import time

import httpx
from passlib.context import CryptContext
from jose import JWTError, jwk, jwt

from app.config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class SupabaseAuthUnavailable(Exception):
    pass


class SupabaseCredentialsRejected(Exception):
    pass


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_access_token(user_id: int) -> str:
    settings = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": str(user_id), "exp": expires}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def request_supabase_auth(grant_type: str, credentials: dict[str, str]) -> dict:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise SupabaseAuthUnavailable("Supabase authentication is not configured")

    try:
        response = httpx.post(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/token",
            params={"grant_type": grant_type},
            headers={"apikey": settings.supabase_publishable_key},
            json=credentials,
            timeout=10,
        )
    except httpx.RequestError as exc:
        raise SupabaseAuthUnavailable from exc

    if response.status_code in (400, 401, 403):
        raise SupabaseCredentialsRejected
    if not response.is_success:
        raise SupabaseAuthUnavailable(
            f"Supabase Auth returned HTTP {response.status_code}"
        )

    try:
        session = response.json()
    except ValueError as exc:
        raise SupabaseAuthUnavailable("Supabase Auth returned invalid JSON") from exc
    if not isinstance(session, dict) or not isinstance(session.get("access_token"), str):
        raise SupabaseAuthUnavailable("Supabase Auth returned an invalid session")
    return session


@lru_cache(maxsize=2)
def _load_jwks(jwks_url: str, cache_epoch: int) -> dict:
    del cache_epoch
    try:
        response = httpx.get(jwks_url, timeout=5)
        response.raise_for_status()
        jwks = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SupabaseAuthUnavailable("Unable to load Supabase signing keys") from exc

    if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
        raise SupabaseAuthUnavailable("Supabase returned an invalid signing-key set")
    return jwks


def verify_supabase_token(token: str) -> dict:
    settings = get_settings()
    if not settings.supabase_jwks_url:
        raise SupabaseAuthUnavailable("SUPABASE_JWKS_URL is not configured")

    jwks = _load_jwks(settings.supabase_jwks_url, int(time.time() // 300))
    try:
        header = jwt.get_unverified_header(token)
        algorithm = header.get("alg")
        if algorithm not in {"ES256", "RS256"}:
            raise JWTError("Unsupported signing algorithm")
        key_data = next(
            (
                key
                for key in jwks["keys"]
                if key.get("kid") == header.get("kid")
                and key.get("alg", algorithm) == algorithm
            ),
            None,
        )
        if key_data is None:
            raise JWTError("Signing key not found")
        claims = jwt.decode(
            token,
            jwk.construct(key_data, algorithm),
            algorithms=[algorithm],
            audience="authenticated",
            issuer=settings.supabase_issuer,
            options={"require_exp": True, "require_sub": True},
        )
    except (JWTError, KeyError, TypeError, ValueError) as exc:
        raise JWTError("Invalid Supabase access token") from exc

    if claims.get("role") != "authenticated":
        raise JWTError("Supabase access token has an invalid role")
    if not isinstance(claims.get("email"), str) or not claims["email"]:
        raise JWTError("Supabase access token has no email claim")
    return claims
