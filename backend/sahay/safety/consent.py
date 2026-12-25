"""The account holder's own acceptance of the disclaimer, versioned by a hash of its wording.

Changing the wording changes the version, so everyone is asked again. The gate sits behind
the `disclaimer_gate` feature flag, which stays off until the wording is chosen. It never
applies to a message that deterministic triage marks as an emergency.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from ..flags import FeatureFlags
from ..store.sql import SqlBackend

CONSENT_REQUIRED_TEXT = (
    "Before we chat, please read and accept Sahay's notice in the app. "
    "If this is an emergency, say what is happening or call 112 now. "
    "If you think about harming yourself, call Tele-MANAS at 14416 (free, 24x7)."
)


def wording_version(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()[:16]


class DisclaimerGate:
    def __init__(self, sql: SqlBackend, flags: FeatureFlags, text: str) -> None:
        self.sql, self.flags, self.text = sql, flags, text
        self.version = wording_version(text)

    async def accepted(self, user_id: str) -> bool:
        rows = await self.sql.fetch(
            "domain", "SELECT 1 AS present FROM disclaimer_acceptances WHERE user_id=? AND wording_version=?",
            (user_id, self.version))
        return bool(rows)

    async def blocks(self, user_id: str) -> bool:
        """True when this member must accept before a non-emergency message is answered."""
        return await self.flags.enabled("disclaimer_gate") and not await self.accepted(user_id)

    async def status(self, user_id: str) -> dict[str, Any]:
        return {"required": await self.flags.enabled("disclaimer_gate"), "accepted": await self.accepted(user_id),
                "version": self.version, "text": self.text}

    async def accept(self, user_id: str, version: str) -> bool:
        """Record acceptance of the wording the user was shown; False if it has changed since."""
        if version != self.version:
            return False
        await self.sql.execute(
            "domain",
            "INSERT INTO disclaimer_acceptances (user_id, wording_version, accepted_at) VALUES (?,?,?) "
            "ON CONFLICT (user_id, wording_version) DO NOTHING",
            (user_id, version, datetime.now(UTC).isoformat()))
        return True
