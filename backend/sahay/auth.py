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
import logging
import time
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from functools import lru_cache
from http.cookies import SimpleCookie

from fastapi import HTTPException, Request

from .config import Settings
from .tenancy import live, people

log = logging.getLogger("sahay.auth")

ROLES = {"member", "ops", "viewer"}  # viewer: public demo, read-only, own sandbox only


@dataclass(frozen=True)
class Principal:
    sub: str
    role: str
    jti: str | None = None
    exp: float | None = None
    auth_time: float | None = None  # when the person last proved who they are
    org: str = "default"  # the organisation, from the signed token or the membership table only
    email: str | None = None  # set only when the identity provider has verified it
    mfa: bool = False  # signed in with a second factor


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def issue(secret: str, sub: str, role: str, ttl_s: int, org: str = "default", email: str | None = None) -> str:
    """`email` is for the laptop sign-in of a live client only: it stands for a verified address and a second factor."""
    if role not in ROLES:
        raise ValueError(role)
    now = int(time.time())
    claims: dict[str, object] = {"sub": sub, "role": role, "jti": uuid.uuid4().hex, "exp": now + ttl_s, "auth_time": now}
    if org != "default":
        claims["org"] = org
    if email:
        claims |= {"email": email.casefold(), "mfa": True}
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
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
        return Principal(sub=str(claims["sub"]), role=claims["role"], jti=str(claims["jti"]), exp=float(claims["exp"]),
                         auth_time=_number(claims.get("auth_time")), org=str(claims.get("org", "default")),
                         email=claims.get("email"), mfa=claims.get("mfa") is True)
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
        raw_amr = claims.get("amr", [])
        amr = {raw_amr} if isinstance(raw_amr, str) else set(raw_amr or [])
        accepted = {value.strip() for value in settings.oidc_ops_mfa_values.split(",") if value.strip()}
        mfa = bool(amr.intersection(accepted))
        if role == "ops" and not mfa:
            raise ValueError("ops MFA assertion missing")
        email = str(claims["email"]).casefold() if claims.get("email") and claims.get("email_verified") is True else None
        # `iat` is renewed by refresh tokens, so only `auth_time` shows a real sign-in.
        return Principal(sub=str(claims["sub"]), role=role, jti=str(claims["jti"]), exp=float(claims["exp"]),
                         auth_time=_number(claims.get("auth_time")), email=email, mfa=mfa)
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


def verify_neon(auth_url: str, token: str) -> dict[str, str]:
    """(sub, email, name) from a Neon Auth token of this project, with a verified email."""
    try:
        import jwt
        origin = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(auth_url))
        claims = jwt.decode(
            token, _neon_keys(auth_url).get_signing_key_from_jwt(token).key, algorithms=["EdDSA"],
            audience=origin, issuer=origin, options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
        if claims.get("emailVerified") is not True or claims.get("banned") is True:
            raise ValueError("email not verified, or the user is banned")
        email = str(claims["email"])
        return {"sub": str(claims["sub"]), "email": email, "name": str(claims.get("name") or email.split("@")[0])}
    except Exception as e:
        log.warning("Google sign-in refused: %s", type(e).__name__)
        raise HTTPException(401, "Google sign-in did not work. Please try again.") from e


@lru_cache(maxsize=1)
def _neon_keys(auth_url: str):
    from jwt import PyJWKClient

    return PyJWKClient(f"{auth_url.rstrip('/')}/.well-known/jwks.json", cache_keys=True, lifespan=300, timeout=3)


async def check_jti_not_revoked(redis, jti: str | None, sql=None) -> None:
    if not jti:
        return
    if redis is None and sql is not None:
        try:
            rows = await sql.fetch("domain", "SELECT 1 AS hit FROM revoked_sessions WHERE jti=? AND expires_at > ?", (jti, time.time()))
        except Exception as exc:  # fail closed, as with Redis
            raise HTTPException(503, "Session revocation service unavailable.") from exc
        if rows:
            raise HTTPException(401, "Session has been revoked.", headers={"WWW-Authenticate": "Bearer"})
        return
    if redis is None:
        return
    try:
        revoked = await redis.get(f"sahay:auth:revoked:jti:{jti}")
    except Exception as exc:
        raise HTTPException(503, "Session revocation service unavailable.") from exc
    if revoked:
        raise HTTPException(401, "Session has been revoked.", headers={"WWW-Authenticate": "Bearer"})


async def revoke_subject(redis, sub: str, exp: float, sql=None) -> None:
    """End every session of an account (used when it is closed)."""
    await revoke_jti(redis, f"sub:{sub}", exp, sql)


async def check_session(redis, p: Principal, sql=None) -> None:
    await check_jti_not_revoked(redis, p.jti, sql)
    await check_jti_not_revoked(redis, f"sub:{p.sub}", sql)


async def revoke_jti(redis, jti: str, exp: float, sql=None) -> None:
    if redis is None and sql is not None:
        await sql.execute("domain", "INSERT INTO revoked_sessions (jti, expires_at) VALUES (?,?) ON CONFLICT (jti) DO UPDATE SET expires_at=excluded.expires_at", (jti, exp))
        return
    if redis is None:
        return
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
    await check_session(getattr(req.app.state, "redis", None), p, req.app.state.agent.deps.sql)
    p = await people.place(_settings(req), req.app.state.agent.deps.sql, p)
    if p.role != "member":
        raise HTTPException(403, "A member session is required for chat.")
    return p


async def demo_member(req: Request) -> Principal:
    """A member of the demo. A live client's records stay in its own system: no upload, no export and no open link."""
    p = await member(req)
    if live.is_live(p.org):
        raise HTTPException(403, "This is not part of your hospital's service. Please ask the hospital.")
    return p


async def recent_member(req: Request) -> Principal:
    """A member who signed in within `reauth_max_age_s`: required before irreversible actions."""
    p = await member(req)
    if p.auth_time is None or time.time() - p.auth_time > _settings(req).reauth_max_age_s:
        raise HTTPException(403, "Please sign in again to confirm it is you.", headers={"X-Reauth-Required": "1"})
    return p


async def ops(req: Request) -> Principal:
    p = await ops_view(req)
    if p.role != "ops":
        raise HTTPException(403, "This needs the operations key.")
    return p


async def ops_view(req: Request) -> Principal:
    """Operations screens that are safe to read: ops, or a demo viewer (who sees only their own data)."""
    s = _settings(req)
    key = req.headers.get("x-ops-key")
    if s.ops_key and key and hmac.compare_digest(key, s.ops_key):
        return Principal(sub="ops-key", role="ops")
    tok = _bearer(req)
    if not tok:
        raise HTTPException(401, "Ops sign-in required.", headers={"WWW-Authenticate": "Bearer"})
    p = verify_principal(s, tok)
    await check_session(getattr(req.app.state, "redis", None), p, req.app.state.agent.deps.sql)
    if p.role not in {"ops", "viewer"}:
        raise HTTPException(403, "This page is for the care-operations team.")
    return p
