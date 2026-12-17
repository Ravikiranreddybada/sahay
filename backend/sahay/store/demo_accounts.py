"""Email + password accounts for the public demo (dev only, behind SAHAY_DEV_LOGIN).

Production sign-in goes through the identity provider (OIDC). These accounts let a demo
visitor sign up and sign in with real credentials: passwords are hashed with scrypt and a
random salt, and a new account starts with no records. They live in the domain database
(Postgres on the hosted demo, so they survive restarts; SQLite locally).
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

from .sql import SqlBackend

_N, _R, _P = 2**14, 8, 1


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)


@dataclass(frozen=True)
class Account:
    id: str
    email: str
    name: str
    city: str


class EmailTaken(Exception):
    pass


class DemoAccounts:
    def __init__(self, sql: SqlBackend) -> None:
        self.sql = sql

    async def create(self, email: str, name: str, city: str, password: str) -> Account:
        email, name, city = email.strip().lower(), name.strip(), city.strip()
        if await self.sql.fetch("domain", "SELECT 1 AS hit FROM demo_accounts WHERE email=?", (email,)):
            raise EmailTaken(email)
        salt = secrets.token_bytes(16)
        pw = await asyncio.to_thread(_hash, password, salt)
        for _ in range(5):
            account_id = f"M{secrets.randbelow(900000) + 100000}"
            try:
                await self.sql.execute(
                    "domain",
                    "INSERT INTO demo_accounts (id, email, name, city, salt, pw_hash, created_at) VALUES (?,?,?,?,?,?,?)",
                    (account_id, email, name, city, salt.hex(), pw.hex(), datetime.now(UTC).isoformat()))
                return Account(account_id, email, name, city)
            except Exception as exc:  # unique violation: the email raced in, or the id collided
                if await self.sql.fetch("domain", "SELECT 1 AS hit FROM demo_accounts WHERE email=?", (email,)):
                    raise EmailTaken(email) from exc
        raise RuntimeError("could not allocate an account id")

    async def social(self, email: str, name: str, subject: str) -> Account:
        """The account of a Neon Auth identity (Google sign-in), made on first sign-in.

        An email that already has a password account is refused, not linked: sign-up does not prove who owns an
        email, so linking could put someone's records in an account another person made and still holds the password to.
        """
        email, marker = email.strip().lower(), f"neon${subject}"  # never equals a hex password hash
        for _ in range(2):
            rows = await self.sql.fetch(
                "domain", "SELECT id, email, name, city, pw_hash FROM demo_accounts WHERE email=?", (email,))
            if rows:
                row = rows[0]
                if row["pw_hash"] != marker:
                    raise EmailTaken(email)
                return Account(row["id"], row["email"], row["name"], row["city"])
            account_id = f"M{secrets.randbelow(900000) + 100000}"
            try:
                await self.sql.execute(
                    "domain",
                    "INSERT INTO demo_accounts (id, email, name, city, salt, pw_hash, created_at) VALUES (?,?,?,?,?,?,?)",
                    (account_id, email, name.strip()[:80], "", "", marker, datetime.now(UTC).isoformat()))
                return Account(account_id, email, name.strip()[:80], "")
            except Exception:  # a second tab got there first, or the id collided: read again
                continue
        raise RuntimeError("could not allocate an account id")

    async def check(self, email: str, password: str) -> Account | None:
        rows = await self.sql.fetch(
            "domain", "SELECT id, email, name, city, salt, pw_hash FROM demo_accounts WHERE email=?",
            (email.strip().lower(),))
        if not rows:
            await asyncio.to_thread(_hash, password, b"0" * 16)  # same work either way: timing does not reveal emails
            return None
        row = rows[0]
        got = await asyncio.to_thread(_hash, password, bytes.fromhex(row["salt"]))
        if not hmac.compare_digest(got.hex(), row["pw_hash"]):
            return None
        return Account(row["id"], row["email"], row["name"], row["city"])

    async def delete(self, account_id: str) -> bool:
        """Remove the credential record after the cross-store erasure workflow succeeds."""
        return bool(await self.sql.execute("domain", "DELETE FROM demo_accounts WHERE id=?", (account_id,)))
