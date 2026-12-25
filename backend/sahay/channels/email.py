"""E-mail: invitations, links to a report, and alerts for staff.

A message goes into the outbox first and the worker sends it, the same way as WhatsApp. Without a
provider key nothing leaves the machine and the row is `simulated`. The outbox log holds the subject and
a masked address only: a link in an e-mail is a key, so it is stored sealed or not at all.

No e-mail names a patient or holds a health value.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
from typing import Any, Literal

import httpx

from ..config import Settings
from ..store.sql import store_call
from .outbox import Outbox, PostgresOutbox, decrypt_outbox, protect_outbox

URL = "https://api.resend.com/emails"
State = Literal["queued", "simulated"]
ADDRESS = re.compile(r"[^@\s<>,;:\"'()\[\]\\]+@[^@\s<>,;:\"'()\[\]\\]+\.[A-Za-z0-9-]{2,}")


@dataclass(frozen=True)
class Letter:
    """One plain e-mail: a few paragraphs and at most one button."""

    subject: str
    lines: tuple[str, ...]
    button: str = ""
    link: str = ""

    def text(self) -> str:
        return "\n\n".join([*self.lines, *([f"{self.button}:\n{self.link}"] if self.link else [])])

    def html(self) -> str:
        paragraphs = "".join(f'<p style="margin:0 0 16px">{escape(line)}</p>' for line in self.lines)
        button = (f'<p style="margin:24px 0"><a href="{escape(self.link, quote=True)}" style="background:#1f2937;color:#ffffff;'
                  f'padding:12px 18px;border-radius:6px;text-decoration:none">{escape(self.button)}</a></p>'
                  f'<p style="margin:0;color:#4b5563;font-size:13px;word-break:break-all">{escape(self.link)}</p>') if self.link else ""
        return ('<!doctype html><html><body style="margin:0;padding:24px;background:#ffffff;color:#111827;'
                f'font:16px/1.5 system-ui,sans-serif"><div style="max-width:560px">{paragraphs}{button}</div></body></html>')


def mask(address: str) -> str:
    name, _, domain = address.partition("@")
    return f"{name[:1]}***@{domain}"


class EmailChannel:
    def __init__(self, settings: Settings, outbox: Outbox | PostgresOutbox, http: httpx.AsyncClient | None = None) -> None:
        self.s, self.outbox, self.http = settings, outbox, http

    @property
    def ready(self) -> bool:
        """True when a message really leaves. The public demo never sends, whatever its settings say."""
        return bool(self.s.env != "demo" and self.s.email_api_key and self.s.email_from and self.s.outbox_encryption_key)

    async def send(self, to: str, letter: Letter, *, kind: str, user_id: str | None = None, dedupe_key: str | None = None) -> State:
        if not ADDRESS.fullmatch(to):
            raise ValueError("this is not one e-mail address")
        if not self.ready:
            await store_call(self.outbox.record, channel="email", recipient=mask(to), user_id=user_id, kind=kind, body=letter.subject,
                             payload={}, status="simulated", dedupe_key=dedupe_key)
            return "simulated"
        assert self.s.outbox_encryption_key is not None  # `ready` checked it
        payload = {"subject": letter.subject, "text": letter.text(), "html": letter.html()}
        recipient, sealed = protect_outbox(to, payload, self.s.outbox_encryption_key)
        await store_call(self.outbox.record, channel="email", recipient=recipient, user_id=user_id, kind=kind, body=letter.subject,
                         payload=sealed, status="pending", dedupe_key=dedupe_key)
        return "queued"

    async def deliver_outbox(self, message: dict[str, Any]) -> None:
        """Send one leased row. The provider drops a second request with the same row id."""
        if not self.ready:
            raise RuntimeError("e-mail is not configured")
        assert self.s.outbox_encryption_key is not None
        opened = decrypt_outbox(message, self.s.outbox_encryption_key)
        body = {"from": self.s.email_from, "to": [opened["recipient"]], **{k: opened["payload"][k] for k in ("subject", "text", "html")}}
        headers = {"Authorization": f"Bearer {self.s.email_api_key}", "Idempotency-Key": message["id"]}
        if self.http is not None:
            response = await self.http.post(URL, json=body, headers=headers)
        else:
            async with httpx.AsyncClient(timeout=10, follow_redirects=False) as http:
                response = await http.post(URL, json=body, headers=headers)
        if response.is_error:  # the provider's text can repeat the address, so only the number is kept
            raise RuntimeError(f"e-mail provider answered {response.status_code}")


# ---------------------------------------------------------------- the letters
def invitation(organisation: str, link: str, days: int) -> Letter:
    return Letter(f"{organisation} invites you to Sahay",
                  (f"{organisation} invites you to its Sahay workspace.",
                   "Sign in with the e-mail address that received this message. Another address does not work.",
                   f"The link works once and ends after {days} day{'s' if days != 1 else ''}. "
                   "If you do not expect this message, ignore it."),
                  "Accept the invitation", link)


def report_ready(organisation: str, link: str, days: int) -> Letter:
    return Letter(f"A report from {organisation}",
                  (f"{organisation} made a report for you.",
                   "To open it, type the birth date in the record. The report is not in this message.",
                   f"The link ends after {days} day{'s' if days != 1 else ''}. "
                   "If you do not expect this message, ignore it and tell the hospital.",
                   "In an emergency, call 112."),
                  "Open the report", link)


def org_report_ready(organisation: str, period: str, link: str) -> Letter:
    return Letter(f"{organisation}: your Sahay report for {period}",
                  (f"The report about {organisation} for {period} is ready.",
                   "Sign in to read it. The numbers are not in this message."),
                  "Open the report", link)


def staff_alert(what: str, urgent: bool, link: str) -> Letter:
    """It says that something waits, not who or what: an e-mail box is not a place for health data."""
    if urgent:
        return Letter("Urgent: an emergency was reported in Sahay", ("The chat gave its emergency answer. Sign in and look at the request now.",),
                      "Open the requests", link)
    return Letter(f"{what[0].upper()}{what[1:]} waits in Sahay", ("Sign in to read it and to answer.",), "Open the requests", link)
