"""Session tokens and roles.

INC-016: the API used to take `user_id` from the request body, and the trace, handoff and KB
endpoints had no auth at all, so anyone who could reach the API could read any user's
conversation and every trace (which carry tool results with order and claim data). Now:

* member tokens carry `sub` = user id. Chat, confirm, threads and feedback use *only* that.
* ops tokens (role "ops") gate traces, handoffs, KB admin, evals and channel tooling.
* development tokens are HMAC-SHA256 signed (stdlib, JWT-shaped: header-free
  `payload.sig`), with expiry. Production verifies JWTs against an OIDC issuer JWKS.

Prod swaps the issuer for the platform's identity provider (OIDC); the dependency
functions below are the only thing the routes see, so that swap touches one file.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.request
from http.cookies import SimpleCookie
from dataclasses import dataclass
from functools import lru_cache

from fastapi import HTTPException, Request

from .config import Settings

ROLES = {"member", "ops"}


@dataclass(frozen=True)
class Principal:
    sub: str
    role: str
    jti: str | None = None
    exp: float | None = None


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue(secret: str, sub: str, role: str, ttl_s: int) -> str:
    if role not in ROLES:
        raise ValueError(role)
    body = _b64(json.dumps({"sub": sub, "role": role, "exp": int(time.time()) + ttl_s}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify(secret: str, token: str) -> Principal:
    try:
        body, sig = token.split(".", 1)
        want = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, want):
            raise ValueError("bad signature")
        claims = json.loads(_unb64(body))
        if claims["exp"] < time.time():
            raise ValueError("expired")
        if claims["role"] not in ROLES:
            raise ValueError("bad role")
        return Principal(sub=str(claims["sub"]), role=claims["role"])
    except (ValueError, KeyError, json.JSONDecodeError) as e:
        raise HTTPException(401, "Invalid session.", headers={"WWW-Authenticate": "Bearer"}) from e


def verify_oidc(settings: Settings, token: str) -> Principal:
    """Validate an externally-issued access token, including signature and registered claims.

    ``PyJWKClient`` caches signing keys, so normal requests do not repeatedly fetch JWKS.
    Keeping this at the API boundary prevents user identity or role data from client bodies.
    """
    if not settings.oidc_issuer or not settings.oidc_audience:
        raise HTTPException(503, "Identity provider is not configured.")
    try:
        import jwt
        jwks = _jwks_client(settings.oidc_issuer)
        signing_key = jwks.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256", "ES256", "PS256"],
            audience=settings.oidc_audience,
            issuer=settings.oidc_issuer,
            options={"require": ["exp", "iat", "sub", "jti"]},
        )
        raw_roles = claims.get(settings.oidc_role_claim, claims.get("role", []))
        roles = {raw_roles} if isinstance(raw_roles, str) else set(raw_roles or [])
        role = "ops" if settings.oidc_ops_role in roles else "member"
        if role == "ops":
            raw_amr = claims.get("amr", [])
            amr = {raw_amr} if isinstance(raw_amr, str) else set(raw_amr or [])
            accepted = {value.strip() for value in settings.oidc_ops_mfa_values.split(",") if value.strip()}
            if not amr.intersection(accepted):
                raise ValueError("ops MFA assertion missing")
        return Principal(sub=str(claims["sub"]), role=role, jti=str(claims["jti"]), exp=float(claims["exp"]))
    except Exception as e:  # PyJWT has several exception types; none should leak to callers.
        raise HTTPException(401, "Invalid identity token.", headers={"WWW-Authenticate": "Bearer"}) from e


@lru_cache(maxsize=8)
def _jwks_client(issuer: str):
    from jwt import PyJWKClient

    document = _oidc_discovery(issuer)
    return PyJWKClient(document["jwks_uri"], cache_keys=True, lifespan=300, timeout=3)


@lru_cache(maxsize=8)
def _oidc_discovery(issuer: str) -> dict[str, str]:
    issuer = issuer.rstrip("/")
    if not issuer.startswith("https://"):
        raise ValueError("OIDC issuer must use HTTPS")
    request = urllib.request.Request(f"{issuer}/.well-known/openid-configuration", headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=3) as response:
        document = json.loads(response.read())
    if document.get("issuer", "").rstrip("/") != issuer or not str(document.get("jwks_uri", "")).startswith("https://"):
        raise ValueError("OIDC discovery issuer or JWKS endpoint is invalid")
    return document


async def check_jti_not_revoked(redis, jti: str | None) -> None:
    if redis is None or not jti:
        return
    try:
        revoked = await redis.get(f"sahay:auth:revoked:jti:{jti}")
    except Exception as exc:
        raise HTTPException(503, "Session revocation service unavailable.") from exc
    if revoked:
        raise HTTPException(401, "Session has been revoked.", headers={"WWW-Authenticate": "Bearer"})


async def revoke_jti(redis, jti: str, exp: float) -> None:
    ttl = max(1, int(exp - time.time()))
    await redis.set(f"sahay:auth:revoked:jti:{jti}", "1", ex=ttl)


def verify_principal(settings: Settings, token: str) -> Principal:
    return verify_oidc(settings, token) if settings.oidc_issuer else verify(settings.auth_secret, token)


def _settings(req: Request) -> Settings:
    return req.app.state.settings


def _bearer(req: Request) -> str | None:
    h = req.headers.get("authorization", "")
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    # The same-origin web proxy forwards this HttpOnly, Secure, SameSite session
    # cookie, so browser JavaScript never reads the OIDC access token.
    cookies = SimpleCookie()
    cookies.load(req.headers.get("cookie", ""))
    session = cookies.get("__Host-sahay-session")
    return session.value if session else None


async def member(req: Request) -> Principal:
    tok = _bearer(req)
    if not tok:
        raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})
    p = verify_principal(_settings(req), tok)
    await check_jti_not_revoked(getattr(req.app.state, "redis", None), p.jti)
    if p.role != "member":
        raise HTTPException(403, "A member session is required for chat.")
    return p


async def ops(req: Request) -> Principal:
    s = _settings(req)
    key = req.headers.get("x-ops-key")
    if s.ops_key and key and hmac.compare_digest(key, s.ops_key):
        return Principal(sub="ops-key", role="ops")
    tok = _bearer(req)
    if not tok:
        raise HTTPException(401, "Ops sign-in required.", headers={"WWW-Authenticate": "Bearer"})
    p = verify_principal(s, tok)
    await check_jti_not_revoked(getattr(req.app.state, "redis", None), p.jti)
    if p.role != "ops":
        raise HTTPException(403, "This page is for the care-operations team.")
    return p
