"""Who may act through a WhatsApp number, and what a "yes" over WhatsApp is allowed to confirm.

Linking: the signed-in member gets a one-time code in the app and sends it from the phone.
That proves control of both the account and the number without any outbound message.

Confirming a write: each confirmation prompt carries a fresh, single-use code bound to that
exact pending action. An old button, or a bare "yes", confirms nothing.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from ..store.sql import SqlBackend

LINK_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LINK_CODE_LENGTH = 8
NONCE_ATTEMPTS = 5


def action_hash(pending: dict[str, Any]) -> str:
    material = json.dumps({"tool": pending.get("tool"), "args": pending.get("args")}, sort_keys=True, default=str)
    return hashlib.sha256(material.encode()).hexdigest()


class WhatsAppOwnership:
    def __init__(self, sql: SqlBackend, *, secret: str, link_ttl_s: int = 600, nonce_ttl_s: int = 300) -> None:
        self.sql = sql
        self._secret = secret.encode()
        self.link_ttl_s, self.nonce_ttl_s = link_ttl_s, nonce_ttl_s

    def _hash(self, *parts: str) -> str:
        return hmac.new(self._secret, "|".join(parts).encode(), hashlib.sha256).hexdigest()

    @staticmethod
    def _expiry(ttl_s: int) -> str:
        return (datetime.now(UTC) + timedelta(seconds=ttl_s)).isoformat()

    async def start_link(self, user_id: str) -> dict[str, Any]:
        code = "".join(secrets.choice(LINK_ALPHABET) for _ in range(LINK_CODE_LENGTH))
        await self.sql.execute(
            "domain",
            "INSERT INTO whatsapp_link_codes (user_id, code_hash, expires_at) VALUES (?,?,?) ON CONFLICT (user_id) "
            "DO UPDATE SET code_hash=excluded.code_hash, expires_at=excluded.expires_at",
            (user_id, self._hash("link", code), self._expiry(self.link_ttl_s)))
        return {"code": code, "send": f"LINK {code}", "expires_in_s": self.link_ttl_s}

    async def complete_link(self, phone: str, code: str) -> str | None:
        """Bind the sending number to the account that issued this code. Single use."""
        digest = self._hash("link", code.upper())
        rows = await self.sql.fetch(
            "domain", "SELECT user_id FROM whatsapp_link_codes WHERE code_hash=? AND expires_at > ?",
            (digest, datetime.now(UTC).isoformat()))
        if not rows:
            return None
        user_id = rows[0]["user_id"]
        if await self.sql.execute(
                "domain", "DELETE FROM whatsapp_link_codes WHERE user_id=? AND code_hash=?", (user_id, digest)) != 1:
            return None
        await self.sql.execute(
            "domain",
            "INSERT INTO whatsapp_links (phone, user_id, verified_at) VALUES (?,?,?) ON CONFLICT (phone) "
            "DO UPDATE SET user_id=excluded.user_id, verified_at=excluded.verified_at",
            (phone, user_id, datetime.now(UTC).isoformat()))
        return user_id

    async def user_for_phone(self, phone: str) -> str | None:
        rows = await self.sql.fetch("domain", "SELECT user_id FROM whatsapp_links WHERE phone=?", (phone,))
        return rows[0]["user_id"] if rows else None

    async def phones_of(self, user_id: str) -> list[str]:
        rows = await self.sql.fetch("domain", "SELECT phone FROM whatsapp_links WHERE user_id=?", (user_id,))
        return [row["phone"] for row in rows]

    async def unlink_phone(self, phone: str) -> bool:
        return await self.sql.execute("domain", "DELETE FROM whatsapp_links WHERE phone=?", (phone,)) > 0

    async def unlink_user(self, user_id: str) -> int:
        return await self.sql.execute("domain", "DELETE FROM whatsapp_links WHERE user_id=?", (user_id,))

    async def issue_nonce(self, user_id: str, thread_id: str, pending: dict[str, Any]) -> str:
        nonce = f"{secrets.randbelow(1_000_000):06d}"
        await self.sql.execute(
            "domain",
            "INSERT INTO whatsapp_confirm_nonces (user_id, thread_id, nonce_hash, action_hash, expires_at, attempts) "
            "VALUES (?,?,?,?,?,0) ON CONFLICT (user_id, thread_id) DO UPDATE SET nonce_hash=excluded.nonce_hash, "
            "action_hash=excluded.action_hash, expires_at=excluded.expires_at, attempts=0",
            (user_id, thread_id, self._hash("nonce", user_id, thread_id, nonce), action_hash(pending),
             self._expiry(self.nonce_ttl_s)))
        return nonce

    async def consume_nonce(self, user_id: str, thread_id: str, nonce: str, pending: dict[str, Any]) -> bool:
        if await self.sql.execute(
                "domain",
                "UPDATE whatsapp_confirm_nonces SET attempts=attempts+1 WHERE user_id=? AND thread_id=? AND attempts < ?",
                (user_id, thread_id, NONCE_ATTEMPTS)) != 1:
            return False
        # The delete is the check: it succeeds only once, for a live code bound to this action.
        return await self.sql.execute(
            "domain",
            "DELETE FROM whatsapp_confirm_nonces WHERE user_id=? AND thread_id=? AND nonce_hash=? AND action_hash=? "
            "AND expires_at > ?",
            (user_id, thread_id, self._hash("nonce", user_id, thread_id, nonce), action_hash(pending),
             datetime.now(UTC).isoformat())) == 1
