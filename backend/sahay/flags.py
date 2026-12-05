"""Feature flags. Every flag is off unless someone turns it on.

Resolution order: the Redis key ``sahay:flag:<name>`` (so a running fleet can be switched
without a deploy), then the ``SAHAY_FLAG_<NAME>`` environment variable, then off. If Redis
cannot be read, the environment value applies.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from typing import Any

log = logging.getLogger("sahay.flags")

FLAGS: dict[str, str] = {
    "retention": "delete rows older than the retention settings (store/retention.py)",
    "disclaimer_gate": "require acceptance of the disclaimer before chat (safety/consent.py)",
}
_ON = {"1", "true", "yes", "on"}
_OFF = {"0", "false", "no", "off"}
REDIS_PREFIX = "sahay:flag:"


class FeatureFlags:
    def __init__(self, redis: Any | None = None, *, env: Mapping[str, str] | None = None) -> None:
        self.redis = redis
        self.env = os.environ if env is None else env

    async def enabled(self, name: str) -> bool:
        if name not in FLAGS:
            raise KeyError(f"unknown feature flag {name!r}")
        if self.redis is not None:
            try:
                value = await self.redis.get(REDIS_PREFIX + name)
            except Exception as exc:  # noqa: BLE001 - fall back to the deployed environment
                log.warning("feature flag %s: redis unavailable (%s)", name, type(exc).__name__)
            else:
                if value is not None:
                    text = (value.decode() if isinstance(value, bytes) else str(value)).strip().lower()
                    if text in _ON | _OFF:
                        return text in _ON
        return self.env.get(f"SAHAY_FLAG_{name.upper()}", "").strip().lower() in _ON
