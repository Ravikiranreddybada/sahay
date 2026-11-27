"""S-9: unauthenticated routes must be rate-limited per real client IP, and the
X-Forwarded-For header must only be trusted when the direct connection is from our own proxy
(otherwise anyone can spoof it to dodge or to frame another IP)."""

import tempfile

import pytest
from fastapi.testclient import TestClient

from sahay.config import get_settings
from sahay.main import _resolve_client_ip


def make_client(monkeypatch, client_ip: str, **env):
    monkeypatch.setenv("SAHAY_DATA_DIR", tempfile.mkdtemp(prefix="sahay-s9-"))
    monkeypatch.setenv("SAHAY_REMINDER_INTERVAL_S", "0")
    monkeypatch.setenv("SAHAY_WHATSAPP_APP_SECRET", "test-app-secret")
    monkeypatch.setenv("SAHAY_UNAUTH_RATE_LIMIT_PER_MIN", "3")
    for k, v in env.items():
        monkeypatch.setenv(f"SAHAY_{k.upper()}", v)
    get_settings.cache_clear()
    import sahay.main as m

    return TestClient(m.app, client=(client_ip, 12345))


# ---------------------------------------------------------------- pure resolver unit tests
def test_s9_forwarded_for_used_only_from_trusted_proxy():
    # direct connection from inside the trusted VPC CIDR: honor X-Forwarded-For
    assert _resolve_client_ip("10.0.0.5", "203.0.113.9", "10.0.0.0/8") == "203.0.113.9"
    # direct connection from outside the trusted CIDR: a spoofed header must be ignored
    assert _resolve_client_ip("198.51.100.1", "203.0.113.9", "10.0.0.0/8") == "198.51.100.1"
    # no header at all: use the direct connection either way
    assert _resolve_client_ip("10.0.0.5", None, "10.0.0.0/8") == "10.0.0.5"


# ---------------------------------------------------------------- route-level behavior
def test_s9_unauthenticated_route_limited_per_ip(monkeypatch):
    # burst capacity floors at 5 (see TokenBucket), so 8 calls guarantees at least one 429
    # regardless of the configured per-minute rate.
    with make_client(monkeypatch, "203.0.113.11") as c:
        codes = [c.post("/v1/auth/dev-login", json={"persona": "ops"}).status_code for _ in range(8)]
    assert codes.count(429) >= 1, "repeated calls from one IP must eventually be rate limited"


def test_s9_two_ips_have_separate_buckets(monkeypatch):
    # one app instance (one limiter), two simulated real client IPs via a trusted-proxy header,
    # so the only thing that can explain separate outcomes is per-key bucket separation.
    with make_client(monkeypatch, "10.0.0.5", trusted_proxy_cidrs="0.0.0.0/0") as c:
        for _ in range(5):
            r = c.post("/v1/auth/dev-login", json={"persona": "ops"}, headers={"x-forwarded-for": "203.0.113.20"})
            assert r.status_code == 200
        exhausted = c.post("/v1/auth/dev-login", json={"persona": "ops"}, headers={"x-forwarded-for": "203.0.113.20"})
        assert exhausted.status_code == 429

        fresh = c.post("/v1/auth/dev-login", json={"persona": "ops"}, headers={"x-forwarded-for": "203.0.113.21"})
        assert fresh.status_code == 200, "a different real client IP must not inherit another IP's exhausted bucket"
