"""Consent for a family member's records: grant and revoke, proven by a code sent to the member.

A grant needs the one-time code delivered to the phone on record for that member, so an
account holder cannot grant themselves access. The phone is registered by operations, never
by the person asking for access. Each change writes a receipt and audit rows in the same
transaction as the consent itself.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..channels.otp import OtpSender
from . import access_audit
from .sql import SqlBackend, Statement

SCOPES = ("medications", "labs", "appointments")
WORDING = ("{grantee} asks to see your {scopes} in Sahay for {days} days. Share this code only if you agree: {code}. "
           "It expires in {minutes} minutes.")
REVOKE_WORDING = "Code to stop sharing your Sahay records: {code}. It expires in {minutes} minutes."
WORDING_VERSION = hashlib.sha256((WORDING + REVOKE_WORDING).encode()).hexdigest()[:16]
MAX_REQUESTS_PER_WINDOW = 3

RECEIPT_INSERT = ("INSERT INTO consent_receipts (receipt_id, consent_id, member_id, grantee_user_id, action, scopes, "
                  "wording_version, channel, created_at) VALUES (?,?,?,?,?,?,?,?,?)")


class ConsentFlowError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


def receipt_row(consent_id: str, member_id: str, grantee: str, action: str, scopes: str | None,
                channel: str) -> tuple[Any, ...]:
    return ("RCT-" + uuid.uuid4().hex, consent_id, member_id, grantee, action, scopes, WORDING_VERSION, channel,
            datetime.now(UTC).isoformat())


def record_revocation_sync(store: Any, *, member_id: str, grantee: str, channel: str, actor: str) -> int:
    """Revoke every active consent through the synchronous domain store (MCP tool path)."""
    active = store.q("SELECT consent_id, scopes FROM consents WHERE member_id=? AND grantee_user_id=? AND revoked=0",
                     (member_id, grantee))
    for consent in active:
        if store.x("UPDATE consents SET revoked=1 WHERE consent_id=? AND revoked=0", (consent["consent_id"],)):
            store.x(RECEIPT_INSERT, receipt_row(consent["consent_id"], member_id, grantee, "revoke", consent["scopes"], channel))
    access_audit.record(store, actor=actor, subject=member_id, action="revoke", scope=None, outcome="allowed",
                        reason=channel)
    return len(active)


class ConsentGrants:
    def __init__(self, sql: SqlBackend, sender: OtpSender | None, *, secret: str, ttl_s: int = 600,
                 max_attempts: int = 5) -> None:
        self.sql, self.sender = sql, sender
        self._secret = secret.encode()
        self.ttl_s, self.max_attempts = ttl_s, max_attempts

    def _hash(self, request_id: str, code: str) -> str:
        return hmac.new(self._secret, f"consent|{request_id}|{code}".encode(), hashlib.sha256).hexdigest()

    def _require_sender(self) -> OtpSender:
        if self.sender is None:
            raise ConsentFlowError(503, "Consent verification is not configured.")
        return self.sender

    async def register_contact(self, member_id: str, phone: str, verified_by: str) -> None:
        """Operations records the member's phone after checking it belongs to them."""
        rows = await self.sql.fetch(
            "domain", "SELECT m.relation, u.phone AS holder_phone FROM members m LEFT JOIN users u "
            "ON u.user_id=m.account_user_id WHERE m.member_id=?", (member_id,))
        if not rows or rows[0]["relation"] == "self":
            raise ConsentFlowError(404, "No family member with that id.")
        if rows[0]["holder_phone"] == phone:
            raise ConsentFlowError(422, "A member's phone cannot be the account holder's phone.")
        now = datetime.now(UTC).isoformat()
        await self.sql.execute(
            "domain",
            "INSERT INTO member_contacts (member_id, phone, verified_by, verified_at) VALUES (?,?,?,?) "
            "ON CONFLICT (member_id) DO UPDATE SET phone=excluded.phone, verified_by=excluded.verified_by, "
            "verified_at=excluded.verified_at", (member_id, phone, verified_by, now))
        await self.sql.execute("domain", access_audit.INSERT, access_audit.event(
            actor=verified_by, subject=member_id, action="contact_registered", scope=None, outcome="allowed"))

    async def _member_of(self, account: str, member_id: str) -> dict[str, Any]:
        rows = await self.sql.fetch(
            "domain", "SELECT member_id, name, relation FROM members WHERE account_user_id=? AND member_id=?",
            (account, member_id))
        if not rows or rows[0]["relation"] == "self":
            raise ConsentFlowError(404, "No family member with that id on your account.")
        return rows[0]

    async def _phone_of(self, member_id: str) -> str:
        rows = await self.sql.fetch("domain", "SELECT phone FROM member_contacts WHERE member_id=?", (member_id,))
        if not rows:
            raise ConsentFlowError(409, "There is no verified phone on record for this member. Contact care support.")
        return rows[0]["phone"]

    async def _open_request(self, *, action: str, member_id: str, grantee: str, consent_id: str | None,
                            scopes: str | None, days: int | None) -> tuple[str, str]:
        now = datetime.now(UTC)
        window = (now - timedelta(seconds=self.ttl_s)).isoformat()
        recent = await self.sql.fetch(
            "domain", "SELECT COUNT(*) AS n FROM consent_requests WHERE member_id=? AND created_at > ?",
            (member_id, window))
        if int(recent[0]["n"]) >= MAX_REQUESTS_PER_WINDOW:
            raise ConsentFlowError(429, "Too many codes were sent to this member. Please wait and try again.")
        request_id = "CRQ-" + uuid.uuid4().hex
        code = f"{secrets.randbelow(1_000_000):06d}"
        await self.sql.execute(
            "domain",
            "INSERT INTO consent_requests (request_id, action, member_id, grantee_user_id, consent_id, scopes, "
            "duration_days, otp_hash, status, attempts, created_at, expires_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (request_id, action, member_id, grantee, consent_id, scopes, days, self._hash(request_id, code), "pending",
             0, now.isoformat(), (now + timedelta(seconds=self.ttl_s)).isoformat()))
        return request_id, code

    async def request_grant(self, account: str, member_id: str, scopes: list[str], days: int) -> dict[str, Any]:
        sender = self._require_sender()
        member = await self._member_of(account, member_id)
        wanted = [scope for scope in SCOPES if scope in set(scopes)]
        if not wanted or set(scopes) - set(SCOPES):
            raise ConsentFlowError(422, f"Scopes must be chosen from: {', '.join(SCOPES)}.")
        phone = await self._phone_of(member["member_id"])
        holder = await self.sql.fetch("domain", "SELECT name FROM users WHERE user_id=?", (account,))
        request_id, code = await self._open_request(action="grant", member_id=member_id, grantee=account,
                                                    consent_id=None, scopes=",".join(wanted), days=days)
        await sender.send(phone, WORDING.format(grantee=holder[0]["name"] if holder else "An account holder",
                                                scopes=", ".join(wanted), days=days, code=code,
                                                minutes=self.ttl_s // 60))
        return {"request_id": request_id, "sent_to": f"******{phone[-4:]}", "expires_in_s": self.ttl_s}

    async def _consume(self, request_id: str, code: str, action: str, grantee: str | None) -> dict[str, Any]:
        """Check the code once. Every try counts; a used or expired request cannot be replayed."""
        invalid = ConsentFlowError(400, "That code is not valid or has expired.")
        now = datetime.now(UTC).isoformat()
        owner = "" if grantee is None else " AND grantee_user_id=?"
        args: tuple[Any, ...] = (request_id, action, self.max_attempts, now) + (() if grantee is None else (grantee,))
        counted = await self.sql.execute(
            "domain",
            "UPDATE consent_requests SET attempts=attempts+1 WHERE request_id=? AND action=? AND status='pending' "
            f"AND attempts < ? AND expires_at > ?{owner}", args)
        if counted != 1:
            raise invalid
        row = (await self.sql.fetch("domain", "SELECT * FROM consent_requests WHERE request_id=?", (request_id,)))[0]
        if not hmac.compare_digest(row["otp_hash"], self._hash(request_id, code)):
            raise invalid
        if await self.sql.execute(
                "domain", "UPDATE consent_requests SET status='verified' WHERE request_id=? AND status='pending'",
                (request_id,)) != 1:
            raise invalid
        return row

    async def verify_grant(self, account: str, request_id: str, code: str) -> dict[str, Any]:
        row = await self._consume(request_id, code, "grant", account)
        today = date.today()
        expires = today + timedelta(days=int(row["duration_days"]))
        consent_id = "CNS-" + uuid.uuid4().hex[:12]
        replaced = await self.sql.fetch(
            "domain", "SELECT consent_id, scopes FROM consents WHERE member_id=? AND grantee_user_id=? AND revoked=0",
            (row["member_id"], account))
        statements: list[Statement] = [
            ("UPDATE consents SET revoked=1 WHERE member_id=? AND grantee_user_id=? AND revoked=0",
             (row["member_id"], account)),
            ("INSERT INTO consents (consent_id, member_id, grantee_user_id, scopes, granted_at, expires_at, revoked) "
             "VALUES (?,?,?,?,?,?,0)",
             (consent_id, row["member_id"], account, row["scopes"], today.isoformat(), expires.isoformat())),
        ]
        statements += [(RECEIPT_INSERT, receipt_row(old["consent_id"], row["member_id"], account, "superseded",
                                                    old["scopes"], "member_otp")) for old in replaced]
        receipt = receipt_row(consent_id, row["member_id"], account, "grant", row["scopes"], "member_otp")
        statements.append((RECEIPT_INSERT, receipt))
        statements.append((access_audit.INSERT, access_audit.event(
            actor=account, subject=row["member_id"], action="grant", scope=row["scopes"], outcome="allowed",
            reason="member_otp")))
        await self.sql.transaction("domain", statements)
        if self.sender is not None:
            await self.sender.send(await self._phone_of(row["member_id"]),
                                   f"Sahay receipt {receipt[0]}: your {row['scopes']} are shared until "
                                   f"{expires.isoformat()}. Keep this receipt number to stop sharing.")
        return {"receipt_id": receipt[0], "consent_id": consent_id, "member_id": row["member_id"],
                "scopes": row["scopes"].split(","), "expires_at": expires.isoformat(),
                "wording_version": WORDING_VERSION}

    async def _revoke(self, member_id: str, grantee: str, consent_id: str, *, actor: str, channel: str) -> str:
        rows = await self.sql.fetch("domain", "SELECT scopes FROM consents WHERE consent_id=? AND revoked=0", (consent_id,))
        if not rows:
            raise ConsentFlowError(409, "That consent is no longer active.")
        receipt = receipt_row(consent_id, member_id, grantee, "revoke", rows[0]["scopes"], channel)
        await self.sql.transaction("domain", [
            ("UPDATE consents SET revoked=1 WHERE consent_id=?", (consent_id,)),
            (RECEIPT_INSERT, receipt),
            (access_audit.INSERT, access_audit.event(actor=actor, subject=member_id, action="revoke", scope=None,
                                                     outcome="allowed", reason=channel)),
        ])
        return receipt[0]

    async def revoke_as_holder(self, account: str, consent_id: str) -> dict[str, Any]:
        rows = await self.sql.fetch(
            "domain", "SELECT member_id FROM consents WHERE consent_id=? AND grantee_user_id=?", (consent_id, account))
        if not rows:
            raise ConsentFlowError(404, "No consent with that id on your account.")
        receipt = await self._revoke(rows[0]["member_id"], account, consent_id, actor=account, channel="account_holder")
        return {"receipt_id": receipt, "status": "revoked"}

    async def request_member_revocation(self, receipt_id: str) -> dict[str, Any]:
        """Public: a member quotes a receipt number. The answer never says whether it exists."""
        sender = self._require_sender()
        rows = await self.sql.fetch(
            "domain",
            "SELECT r.member_id, r.grantee_user_id, r.consent_id FROM consent_receipts r JOIN consents c "
            "ON c.consent_id=r.consent_id WHERE r.receipt_id=? AND c.revoked=0", (receipt_id,))
        request_id = "CRQ-" + uuid.uuid4().hex
        if rows:
            row = rows[0]
            try:
                phone = await self._phone_of(row["member_id"])
                request_id, code = await self._open_request(
                    action="revoke", member_id=row["member_id"], grantee=row["grantee_user_id"],
                    consent_id=row["consent_id"], scopes=None, days=None)
            except ConsentFlowError:
                pass  # same answer as an unknown receipt
            else:
                await sender.send(phone, REVOKE_WORDING.format(code=code, minutes=self.ttl_s // 60))
        return {"request_id": request_id, "expires_in_s": self.ttl_s,
                "detail": "If that receipt is active, a code was sent to the phone on record."}

    async def verify_member_revocation(self, request_id: str, code: str) -> dict[str, Any]:
        row = await self._consume(request_id, code, "revoke", None)
        receipt = await self._revoke(row["member_id"], row["grantee_user_id"], row["consent_id"],
                                     actor=row["member_id"], channel="member_otp")
        return {"receipt_id": receipt, "status": "revoked"}

    async def list_for(self, account: str) -> dict[str, Any]:
        consents = await self.sql.fetch(
            "domain",
            "SELECT consent_id, member_id, scopes, granted_at, expires_at, revoked FROM consents "
            "WHERE grantee_user_id=? ORDER BY granted_at DESC", (account,))
        receipts = await self.sql.fetch(
            "domain",
            "SELECT receipt_id, consent_id, member_id, action, scopes, wording_version, channel, created_at "
            "FROM consent_receipts WHERE grantee_user_id=? ORDER BY created_at DESC", (account,))
        members = await self.sql.fetch(
            "domain", "SELECT member_id, name, relation FROM members WHERE account_user_id=? AND relation <> 'self' "
            "ORDER BY member_id", (account,))
        # `available`: whether a new grant can be started at all, which needs a way to send the member a code
        return {"consents": consents, "receipts": receipts, "members": members, "available": self.sender is not None}
