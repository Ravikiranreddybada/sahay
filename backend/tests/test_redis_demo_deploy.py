from __future__ import annotations

import os
from datetime import timedelta, timezone
from pathlib import Path

import pytest
import yaml

from sahay.config import Settings
from sahay.factory import redis_client_options, redis_security_valid

BLUEPRINT = Path(__file__).resolve().parents[2] / "render.yaml"


def test_e4_5_timeouts_come_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SAHAY_REDIS_URL", "rediss://default:token@cache.example:6379")
    monkeypatch.setenv("SAHAY_REDIS_SOCKET_TIMEOUT_S", "2.0")
    monkeypatch.setenv("SAHAY_REDIS_SOCKET_CONNECT_TIMEOUT_S", "3.0")
    settings = Settings()
    options = redis_client_options(settings)
    assert options["socket_timeout"] == 2.0
    assert options["socket_connect_timeout"] == 3.0
    assert redis_security_valid(settings)


def test_e4_5_blueprint_sets_redis_url_and_longer_timeouts() -> None:
    env = {e["key"]: e for e in yaml.safe_load(BLUEPRINT.read_text())["services"][0]["envVars"]}
    assert env["SAHAY_REDIS_URL"].get("sync") is False  # a secret: set in the dashboard, never in the file
    assert "value" not in env["SAHAY_REDIS_URL"]
    # The 0.25 s default made /readyz return 503 from Render.
    assert float(env["SAHAY_REDIS_SOCKET_TIMEOUT_S"]["value"]) >= 1.0
    assert float(env["SAHAY_REDIS_SOCKET_CONNECT_TIMEOUT_S"]["value"]) >= 1.0


@pytest.mark.skipif(not os.environ.get("SAHAY_TEST_REDIS_URL"), reason="needs a real Redis: set SAHAY_TEST_REDIS_URL")
async def test_e4_5_round_trip_with_demo_timeouts() -> None:
    import redis.asyncio as aioredis

    settings = Settings(redis_url=os.environ["SAHAY_TEST_REDIS_URL"], redis_socket_timeout_s=2.0, redis_socket_connect_timeout_s=3.0)
    client = aioredis.from_url(str(settings.redis_url), **redis_client_options(settings))
    try:
        assert await client.ping()
        await client.set("sahay:test:e4-5", "1", ex=30)
        assert await client.get("sahay:test:e4-5") == b"1"
        await client.delete("sahay:test:e4-5")
    finally:
        await client.aclose()


def test_postgres_date_columns_keep_the_sqlite_shape() -> None:
    """Seeded order dates are midnight UTC in timestamptz columns; the tools must still quote a plain date.

    With a full timestamp the model reworded the date and the groundedness check rejected the answer on Neon
    ("I don't have a verified source"), while SQLite answered the same question.
    """
    from datetime import UTC, datetime

    from sahay.mcp_servers.store import _plain

    assert _plain(datetime(2026, 12, 14, tzinfo=UTC)) == "2026-12-14"
    assert _plain(datetime(2026, 12, 14, 9, 30, tzinfo=UTC)) == "2026-12-14T09:30:00+00:00"
    assert _plain(datetime(2026, 12, 14, 0, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))) == "2026-12-14T00:00:00+05:30"
