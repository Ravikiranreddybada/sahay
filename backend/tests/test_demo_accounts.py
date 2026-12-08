"""Demo email accounts: sign up, sign in, duplicate email, wrong password, token works."""

import sqlite3
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sahay.config import get_settings
from sahay.store.demo_accounts import DemoAccounts, EmailTaken
from sahay.store.sql import SqliteSql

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
    finally:
        mp.undo()
        get_settings.cache_clear()
