"""OIDC trust-boundary tests with locally signed RSA access tokens."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from sahay import auth
from sahay.config import Settings


class _Key:
    def __init__(self, key):
        self.key = key


class _JWKS:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return _Key(self.key)


def test_prod_oidc_validates_signature_issuer_audience_expiry_and_role(monkeypatch):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(auth, "_jwks_client", lambda issuer: _JWKS(private.public_key()))
    settings = Settings(oidc_issuer="https://issuer.example", oidc_audience="sahay-api")
    now = int(time.time())

    def token(**changes):
        claims = {"iss": settings.oidc_issuer, "aud": settings.oidc_audience,
                  "sub": "member-123", "iat": now, "exp": now + 60, "jti": "token-id", "roles": ["ops"], "amr": ["pwd", "mfa"]}
        claims.update(changes)
        return jwt.encode(claims, private, algorithm="RS256")

    assert auth.verify_principal(settings, token()).role == "ops"
    assert auth.verify_principal(settings, token(roles=["member"])).role == "member"
    with pytest.raises(HTTPException):
        auth.verify_principal(settings, token(amr=["pwd"]))
    for changes in ({"aud": "other-api"}, {"iss": "https://other.example"}, {"exp": now - 1}):
        with pytest.raises(HTTPException) as error:
            auth.verify_principal(settings, token(**changes))
        assert error.value.status_code == 401
    with pytest.raises(HTTPException):
        auth.verify_principal(settings, auth.issue(settings.auth_secret, "member-123", "ops", 60))
