from __future__ import annotations

from sahay.config import Settings
from sahay.factory import redis_client_options, redis_security_valid


def test_d10_client_options_applied() -> None:
    options = redis_client_options(Settings(redis_url="rediss://cache.example:6379/0", redis_auth_token="secret"))
    assert options == {
        "max_connections": 100,
        "health_check_interval": 30,
        "retry_on_timeout": True,
        "socket_timeout": 0.25,
        "socket_connect_timeout": 0.5,
        "password": "secret",
    }


def test_d10_prod_requires_tls_or_auth_setting() -> None:
    assert redis_security_valid(Settings(redis_url="rediss://cache.example:6379/0"))
    assert redis_security_valid(Settings(redis_url="redis://cache.example:6379/0", redis_auth_token="secret"))
    assert not redis_security_valid(Settings(redis_url="redis://cache.example:6379/0"))


def test_d10_key_prefixes_distinct() -> None:
    import inspect

    from sahay.reliability.redis_backends import RedisAdmissionController, RedisTokenBucket

    limiter = inspect.signature(RedisTokenBucket.__init__).parameters["prefix"].default
    admission = inspect.signature(RedisAdmissionController.__init__).parameters["key"].default
    assert limiter == "sahay:rl:"
    assert admission == "sahay:admission:turns"
    assert "sahay:sc:" != limiter
