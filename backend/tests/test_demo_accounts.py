"""Demo email accounts: sign up, sign in, duplicate email, wrong password, token works."""

import sqlite3
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519
from fastapi import HTTPException
from fastapi.testclient import TestClient

from sahay import auth
from sahay.config import get_settings
from sahay.store.demo_accounts import DemoAccounts, EmailTaken
from sahay.store.sql import SqliteSql

URL = "https://auth.example/neondb/auth"
SCHEMA = (Path(__file__).parents[1] / "migrations" / "021_demo_accounts.sql").read_text()


@pytest.mark.asyncio
async def test_store_hashes_and_checks(tmp_path: Path):
    db = tmp_path / "domain.sqlite"
    with sqlite3.connect(db) as c:
        c.executescript(SCHEMA)
    store = DemoAccounts(SqliteSql({"domain": db}))
    a = await store.create("Meera@Example.com", "Meera", "Chennai", "care-pass-123")
    assert a.id.startswith("M") and a.email == "meera@example.com"
    with sqlite3.connect(db) as c:
        assert "care-pass-123" not in c.execute("SELECT pw_hash FROM demo_accounts").fetchone()[0]
    assert await store.check("meera@example.com", "care-pass-123") == a
    assert await store.check("meera@example.com", "wrong") is None
    assert await store.check("nobody@example.com", "care-pass-123") is None
    with pytest.raises(EmailTaken):
        await store.create("MEERA@example.com", "X", "", "another-pass")


@pytest.mark.asyncio
async def test_social_account_is_reused_and_never_linked_to_a_password_account(tmp_path: Path):
    db = tmp_path / "domain.sqlite"
    with sqlite3.connect(db) as c:
        c.executescript(SCHEMA)
    store = DemoAccounts(SqliteSql({"domain": db}))
    first = await store.social("Ravi@Example.com", "Ravi", "g-1")
    assert await store.social("ravi@example.com", "Other", "g-1") == first
    assert await store.check("ravi@example.com", "neon$g-1") is None
    with pytest.raises(EmailTaken):
        await store.social("ravi@example.com", "Ravi", "g-2")
    await store.create("meera@example.com", "Meera", "", "care-pass-123")
    with pytest.raises(EmailTaken):
        await store.social("meera@example.com", "Meera", "g-3")


def test_neon_token_checks(monkeypatch: pytest.MonkeyPatch):
    key = ed25519.Ed25519PrivateKey.generate()
    monkeypatch.setattr(auth, "_neon_keys", lambda _: SimpleNamespace(
        get_signing_key_from_jwt=lambda _: SimpleNamespace(key=key.public_key())))
    good = {"iss": "https://auth.example", "aud": "https://auth.example", "sub": "g-1", "email": "a@example.com",
            "emailVerified": True, "iat": int(time.time()), "exp": int(time.time()) + 60}

    def token(**change):
        return jwt.encode({**good, **change}, key, algorithm="EdDSA")

    assert auth.verify_neon(URL, token()) == {"sub": "g-1", "email": "a@example.com", "name": "a"}
    for bad in ({"aud": "https://another.example"}, {"iss": "https://evil.example"}, {"exp": 1}, {"emailVerified": False}, {"banned": True}):
        with pytest.raises(HTTPException) as e:
            auth.verify_neon(URL, token(**bad))
        assert e.value.status_code == 401


def test_signup_signin_api():
    mp = pytest.MonkeyPatch()
    mp.setenv("SAHAY_DATA_DIR", tempfile.mkdtemp(prefix="sahay-accounts-"))
    mp.setenv("SAHAY_REMINDER_INTERVAL_S", "0")
    get_settings.cache_clear()
    from sahay.main import app
    try:
        with TestClient(app) as client:
            body = {"name": "Meera Iyer", "email": "meera@example.com", "password": "care-pass-123", "city": "Chennai"}
            r = client.post("/v1/auth/dev-signup", json=body)
            assert r.status_code == 200, r.text
            sub = r.json()["sub"]
            assert client.post("/v1/auth/dev-signup", json=body).status_code == 409
            assert client.post("/v1/auth/dev-signup", json={**body, "email": "x@example.com", "password": "short"}).status_code == 422
            assert client.post("/v1/auth/dev-signin", json={"email": "meera@example.com", "password": "nope"}).status_code == 401
            r = client.post("/v1/auth/dev-signin", json={"email": "MEERA@example.com", "password": "care-pass-123"})
            assert r.status_code == 200 and r.json()["sub"] == sub
            me = client.get("/v1/me", headers={"authorization": f"Bearer {r.json()['token']}"})
            assert me.json() == {"user_id": sub}
            # Google via Neon Auth: off without the Auth URL; with one, the verified identity gets an ordinary session
            gt = {"token": "x" * 40}
            assert client.post("/v1/auth/neon", json=gt).status_code == 404
            app.state.settings.neon_auth_url = URL
            mp.setattr(auth, "verify_neon", lambda *_: {"sub": "g-9", "email": "new@example.com", "name": "New"})
            g = client.post("/v1/auth/neon", json=gt)
            assert g.status_code == 200, g.text
            assert client.get("/v1/me", headers={"authorization": f"Bearer {g.json()['token']}"}).status_code == 200
            mp.setattr(auth, "verify_neon", lambda *_: {"sub": "g-9", "email": "meera@example.com", "name": "M"})
            assert client.post("/v1/auth/neon", json=gt).status_code == 409
    finally:
        mp.undo()
        get_settings.cache_clear()
