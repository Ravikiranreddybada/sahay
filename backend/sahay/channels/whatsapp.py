"""WhatsApp channel (Meta WhatsApp Cloud API).

Inbound:  Meta -> POST /v1/channels/whatsapp/webhook (signed with the app secret)
          -> verify X-Hub-Signature-256 -> dedupe message id -> verified number -> member
          -> same Agent as the web chat (same graph, guards, verifier, traces).
Outbound: text replies; a write that needs confirmation becomes an interactive message with
          Yes / No buttons, and the button reply resumes the paused graph.

A number acts for an account only after it sent back a one-time code from the app, and a
write is confirmed only by the fresh code printed in that prompt (channels/ownership.py).

Replies are keyed by the inbound message id, so processing a message again never records a
second reply. Delivery to Meta is at-least-once.

The channel is a thin adapter on purpose: every safety property (emergency triage, scoped
tools, write confirmation, grounding) comes from the agent, so WhatsApp cannot be a weaker
door into the system than the web app.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import Settings
from ..safety.pii import redact
from ..store.sql import store_call
from .outbox import Outbox, PostgresOutbox, decrypt_outbox, protect_outbox
from .ownership import WhatsAppOwnership, action_hash

GRAPH = "https://graph.facebook.com/v21.0"
YES = {"yes", "y", "haan", "ha", "han", "confirm", "ok", "okay", "go ahead", "confirm_yes"}
NO = {"no", "n", "nahi", "nahin", "cancel", "stop", "don't", "dont", "confirm_no"}
CITE = re.compile(r"\s*\[(?:[a-z_][a-z0-9_-]*#[a-z0-9-]+|tool:[a-z_]+)\]")
CONFIRM = re.compile(r"^(?P<word>[a-z_' ]+?)(?:[\s:#-]+(?P<code>\d{6}))?$")
LINK = re.compile(r"^link[\s:]+([a-z0-9]{8})$", re.I)
MAX_BODY = 4096
UNLINKED_TEXT = ("This number isn't linked to a Sahay account yet. In the app, ask for a WhatsApp link code, "
                 "then send LINK followed by the code from this number.")
Fence = Callable[[], Awaitable[None]]


@dataclass
class Inbound:
    msg_id: str
    phone: str
    text: str


def verify_signature(app_secret: str, raw_body: bytes, header: str | None) -> bool:
    if not header or not header.startswith("sha256="):
        return False
    want = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header[7:], want)


def parse(payload: dict[str, Any]) -> list[Inbound]:
    """Pull user messages out of a Cloud API webhook body; ignore delivery/read statuses."""
    out: list[Inbound] = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            for m in (change.get("value") or {}).get("messages", []) or []:
                t = m.get("type")
                if t == "text":
                    text = (m.get("text") or {}).get("body", "")
                elif t == "interactive":
                    it = m.get("interactive") or {}
                    text = (it.get("button_reply") or it.get("list_reply") or {}).get("id", "")
                elif t == "button":
                    text = (m.get("button") or {}).get("payload", "")
                else:
                    text = ""  # images, voice notes: answered with a fallback below
                out.append(Inbound(msg_id=m.get("id", ""), phone=re.sub(r"\D", "", m.get("from", "")), text=text.strip()))
    return out


def to_whatsapp_text(answer: str) -> str:
    """Citations are for the web UI and the verifier; on a phone they are noise."""
    return CITE.sub("", answer).strip()[:MAX_BODY]


def reply_key(msg_id: str) -> str:
    # Hashed: a Meta message id encodes the sender's number.
    return "reply:" + hashlib.sha256(msg_id.encode()).hexdigest()


def read_decision(text: str) -> tuple[bool | None, str | None]:
    """(approved, code) for a yes/no reply; (None, None) for any other message."""
    match = CONFIRM.match(text.lower().strip(" .!"))
    if not match:
        return None, None
    word = match["word"].strip()
    if word in YES:
        return True, match["code"]
    if word in NO:
        return False, match["code"]
    return None, None


class WhatsAppChannel:
    def __init__(self, settings: Settings, agent: Any, outbox: Outbox | PostgresOutbox,
                 http: httpx.AsyncClient | None = None, ownership: WhatsAppOwnership | None = None) -> None:
        self.s, self.agent, self.outbox = settings, agent, outbox
        self.http = http
        self.ownership = ownership

    async def member_for(self, phone: str) -> str | None:
        if self.s.whatsapp_link_required:
            if self.ownership is None:
                raise RuntimeError("WhatsApp ownership service is not configured")
            return await self.ownership.user_for_phone(phone)
        from ..mcp_servers import servers

        rows = await asyncio.to_thread(servers.store().q, "SELECT user_id FROM users WHERE phone=?", (phone,))
        return rows[0]["user_id"] if rows else None

    async def handle(self, msg: Inbound, *, already_queued: bool = False, fence: Fence | None = None) -> list[str]:
        """Process one inbound message; returns the outbox ids of the replies.

        `fence` raises if the caller no longer owns this message; it runs before the reply
        is written.
        """
        if not msg.msg_id or (not already_queued and not await store_call(self.outbox.first_time, msg.msg_id)):
            return []
        key = reply_key(msg.msg_id)
        if existing := await store_call(self.outbox.find_by_key, key):
            return [existing]  # a re-run after the reply was written: do not run the turn again

        async def reply(user_id: str | None, body: str, kind: str = "reply") -> list[str]:
            if fence is not None:
                await fence()
            return [await self.send_text(msg.phone, user_id, body, kind=kind, dedupe_key=key)]

        if self.ownership is not None and (link := LINK.match(msg.text)):
            linked = await self.ownership.complete_link(msg.phone, link[1])
            if linked is None:
                return await reply(None, "That link code is not valid or has expired. Please get a new one in the app.", "link")
            return await reply(linked, "This number is now linked to your Sahay account. If that was not you, reply UNLINK.", "link")
        user_id = await self.member_for(msg.phone)
        if user_id is None:
            return await reply(None, UNLINKED_TEXT, "unlinked")
        if self.ownership is not None and msg.text.strip().lower() == "unlink":
            await self.ownership.unlink_phone(msg.phone)
            return await reply(user_id, "This number is no longer linked to a Sahay account.", "link")
        if not msg.text:
            return await reply(user_id, "I can read text messages only for now. Please type your question.", "unsupported")
        thread_id = f"wa-{msg.phone}"
        cfg = {"configurable": {"thread_id": self.agent.thread_key(user_id, thread_id)}}
        approved, code = read_decision(msg.text)
        pending = await self.agent._pending(cfg) if approved is not None else None
        if pending and approved:
            if code is None or self.ownership is None or not await self.ownership.consume_nonce(user_id, thread_id, code, pending):
                return await self._ask_confirmation(
                    msg.phone, user_id, thread_id, pending, "Please confirm again with the new code.", key, fence)
            res = await self.agent.run_turn(user_id=user_id, thread_id=thread_id,
                                            resume={"approved": True, "action": action_hash(pending)})
        elif pending:
            res = await self.agent.run_turn(user_id=user_id, thread_id=thread_id, resume={"approved": False})
        else:
            res = await self.agent.run_turn(user_id=user_id, thread_id=thread_id, message=msg.text)
        if res.get("status") == "needs_confirmation":
            return await self._ask_confirmation(msg.phone, user_id, thread_id, res.get("pending_action") or {},
                                                res.get("answer") or "Please confirm.", key, fence)
        return await reply(user_id, to_whatsapp_text(res.get("answer") or ""))

    async def _ask_confirmation(self, phone: str, user_id: str, thread_id: str, pending: dict[str, Any], question: str,
                                key: str, fence: Fence | None) -> list[str]:
        if fence is not None:
            await fence()
        if self.ownership is None:
            return [await self.send_text(phone, user_id, "Please confirm this in the Sahay app.", dedupe_key=key)]
        nonce = await self.ownership.issue_nonce(user_id, thread_id, pending)
        summary = pending.get("summary") or question
        prompt = summary if summary == question else f"{question} {summary}"
        return [await self.send_buttons(phone, user_id, prompt, nonce=nonce, dedupe_key=key)]

    # ------------------------------------------------------------------ outbound
    async def send_text(self, to: str, user_id: str | None, body: str, kind: str = "reply",
                        dedupe_key: str | None = None) -> str:
        payload = {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": body[:MAX_BODY]}}
        return await self._deliver(to, user_id, kind, body, payload, dedupe_key=dedupe_key)

    def _live(self) -> bool:
        return bool(self.s.whatsapp_access_token and self.s.whatsapp_phone_number_id)

    def can_send_reminders(self) -> bool:
        """Live proactive messages need an approved template; simulated ones do not."""
        return bool(self.s.whatsapp_reminder_template_id) or not self._live()

    async def send_reminder(self, to: str, user_id: str | None, body: str, kind: str,
                            dedupe_key: str | None = None) -> str:
        if not self.can_send_reminders():
            raise RuntimeError("proactive WhatsApp reminder needs SAHAY_WHATSAPP_REMINDER_TEMPLATE_ID")
        template = self.s.whatsapp_reminder_template_id
        if not template:  # simulated only: nothing leaves the machine
            return await self.send_text(to, user_id, body, kind=kind, dedupe_key=dedupe_key)
        payload = {"messaging_product": "whatsapp", "to": to, "type": "template",
                   "template": {"name": template, "language": {"code": "en"},
                                "components": [{"type": "body", "parameters": [{"type": "text", "text": body[:1024]}]}]}}
        return await self._deliver(to, user_id, kind, body, payload, dedupe_key=dedupe_key)

    async def send_buttons(self, to: str, user_id: str | None, body: str, *, nonce: str,
                           dedupe_key: str | None = None) -> str:
        suffix = (f"\n\nTap Yes, or reply YES {nonce} to confirm. Reply NO to stop. "
                  f"The code expires in {self.s.whatsapp_nonce_ttl_s // 60} minutes.")
        text = body[: 1024 - len(suffix)] + suffix
        payload = {
            "messaging_product": "whatsapp", "to": to, "type": "interactive",
            "interactive": {"type": "button", "body": {"text": text}, "action": {"buttons": [
                {"type": "reply", "reply": {"id": f"confirm_yes:{nonce}", "title": "Yes, go ahead"}},
                {"type": "reply", "reply": {"id": "confirm_no", "title": "No"}},
            ]}},
        }
        # Outside dev and the synthetic demo (whose simulator reads this log) the code is never stored readably.
        logged = text if self.s.env in {"dev", "demo"} else text.replace(nonce, "******")
        return await self._deliver(to, user_id, "confirm", logged, payload, dedupe_key=dedupe_key)

    async def deliver_outbox(self, message: dict[str, Any]) -> None:
        """Send an already-persisted outbox row without creating another row.

        This is the worker-facing transport operation.  It deliberately raises
        on failure so :class:`OutboxWorker` owns retry policy and fencing.
        """
        if message["channel"] != "whatsapp":
            raise ValueError(f"WhatsApp channel cannot deliver {message['channel']!r}")
        if message.get("payload", {}).get("_sealed_delivery"):
            if not self.s.outbox_encryption_key:
                raise RuntimeError("outbox decryption key is not configured")
            message = decrypt_outbox(message, self.s.outbox_encryption_key)
        if not (self.s.whatsapp_access_token and self.s.whatsapp_phone_number_id):
            raise RuntimeError("WhatsApp credentials are not configured")
        url = f"{GRAPH}/{self.s.whatsapp_phone_number_id}/messages"
        # The outbox row id is the same on every resend. Meta does not deduplicate on it:
        # `biz_opaque_callback_data` only echoes it in status webhooks, for correlation.
        headers = {"Authorization": f"Bearer {self.s.whatsapp_access_token}", "Idempotency-Key": message["id"]}
        payload = {**message["payload"], "biz_opaque_callback_data": message["id"]}
        if self.http is not None:
            response = await self.http.post(url, json=payload, headers=headers)
        else:
            async with httpx.AsyncClient(timeout=10) as http:
                response = await http.post(url, json=payload, headers=headers)
        response.raise_for_status()

    async def _deliver(self, to: str, user_id: str | None, kind: str, body: str, payload: dict[str, Any],
                       *, dedupe_key: str | None = None) -> str:
        logged = redact(body).text  # the outbox is a log: same PII rule as traces
        recipient, safe_payload = to, payload
        if self.s.outbox_encryption_key:
            recipient, safe_payload = protect_outbox(to, payload, self.s.outbox_encryption_key)
        # Never call the provider from the API request process. The dedicated
        # worker leases this durable record, so deploys and request-process
        # crashes cannot silently drop an outbound clinical message.
        status = "pending" if self._live() else "simulated"
        return await store_call(self.outbox.record, channel="whatsapp", recipient=recipient, user_id=user_id, kind=kind,
                                body=logged, payload=safe_payload, status=status, dedupe_key=dedupe_key)
