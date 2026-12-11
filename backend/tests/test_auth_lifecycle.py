from __future__ import annotations

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from sahay import auth
from sahay.agent.runner import Agent
from sahay.config import Settings


@pytest.mark.asyncio
async def test_s5_revoked_jti_rejected() -> None:
    class Redis:
        async def get(self, key):
            return b"revoked" if key.endswith(":jti-1") else None

    with pytest.raises(HTTPException) as error:
        await auth.check_jti_not_revoked(Redis(), "jti-1")
    assert error.value.status_code == 401
    await auth.check_jti_not_revoked(Redis(), "jti-2")


@pytest.mark.asyncio
async def test_s5_logout_revokes_current_token() -> None:
    class Redis:
        value = None
        async def set(self, key, value, ex):
            self.value = (key, value, ex)

    redis = Redis()
    await auth.revoke_jti(redis, "jti-1", time.time() + 30)
    assert redis.value[0].endswith(":jti-1")
    assert redis.value[2] <= 30
    with pytest.raises(HTTPException):
        await auth.check_jti_not_revoked(redis, "jti-1")


def test_phase_e_local_sessions_have_jti() -> None:
    principal = auth.verify("x" * 32, auth.issue("x" * 32, "member", "member", 60))
    assert principal.jti and principal.exp


def test_s5_id_token_not_accepted_as_api_token(monkeypatch) -> None:
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(auth, "_jwks_client", lambda _issuer: _Key(private.public_key()))
    settings = Settings(oidc_issuer="https://issuer.example", oidc_audience="sahay-api")
    now = int(time.time())
    token = jwt.encode({"iss": settings.oidc_issuer, "aud": "web-client", "sub": "member", "iat": now,
                        "exp": now + 30, "jti": "jti"}, private, algorithm="RS256")
    with pytest.raises(HTTPException):
        auth.verify_principal(settings, token)


class _Key:
    def __init__(self, key):
        self.key = key


def test_s5_discovery_used_for_jwks(monkeypatch) -> None:
    calls = []

    class Client:
        def __init__(self, url, **_kwargs):
            calls.append(url)

    monkeypatch.setattr(auth, "_oidc_discovery", lambda issuer: {"issuer": issuer, "jwks_uri": "https://keys.example/set"})
    monkeypatch.setattr("jwt.PyJWKClient", Client)
    auth._jwks_client.cache_clear()
    auth._jwks_client("https://issuer.example")
    assert calls == ["https://keys.example/set"]
    auth._jwks_client.cache_clear()


def test_s5_sub_with_colon_does_not_collide() -> None:
    assert Agent.thread_key("a:b", "c") != Agent.thread_key("a", "b:c")

