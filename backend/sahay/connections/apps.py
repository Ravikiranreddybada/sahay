"""The outside apps that staff can use, with the exact tools and arguments that Sahay allows (ADR-0026).

The descriptions and argument lists here are ours. A server cannot add a tool, change a description or ask for
another argument: only what is in this file can be called, and only if the server still has it.
Tool names: Google's public `tools/list`, read 2026-12-25; Slack's MCP guide and tool definitions, same day.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import jsonschema

TEXT = {"type": "string", "minLength": 1, "maxLength": 500}
IDENT = {"type": "string", "minLength": 1, "maxLength": 200, "pattern": r"^[\w.@:+=/-]+$"}
MAIL = {"type": "string", "maxLength": 200, "pattern": r"^[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\"]+$"}
MAILS = {"type": "array", "items": MAIL, "minItems": 1, "maxItems": 10}
BODY = {"type": "string", "minLength": 1, "maxLength": 5000}
TIME = {"type": "string", "pattern": r"^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?$", "description": "local time, for example 2026-12-28T10:00:00"}
ZONE = {"type": "string", "maxLength": 60, "pattern": r"^[A-Za-z_]+(/[A-Za-z_+-]+)*$", "description": "for example Asia/Kolkata"}
WORDS = {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 80}, "minItems": 1, "maxItems": 6,
         "description": "single words; all of them must appear"}


def _count(most: int) -> dict[str, Any]:
    return {"type": "integer", "minimum": 1, "maximum": most}


@dataclass(frozen=True)
class AppTool:
    name: str
    what: str
    properties: dict[str, Any]
    required: tuple[str, ...] = ()
    asks: str = ""  # a write: what the person reads before the yes

    @property
    def schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": self.properties, "required": list(self.required), "additionalProperties": False}

    def check(self, args: dict[str, Any]) -> str | None:
        """What is wrong with these arguments, in words the model can use. None when they are fine."""
        try:
            jsonschema.validate(args, self.schema)
        except jsonschema.ValidationError as exc:
            return f"{'.'.join(str(x) for x in exc.absolute_path) or 'arguments'}: not allowed or missing"
        return None


@dataclass(frozen=True)
class App:
    id: str
    name: str
    mcp_url: str
    authorize_url: str
    token_url: str
    revoke_url: str
    scopes: tuple[str, ...]
    write_scopes: tuple[str, ...]
    tools: tuple[AppTool, ...]
    pkce: bool
    extra: dict[str, str] = field(default_factory=dict)  # more parameters of the sign-in page

    def allowed(self, may_write: bool) -> dict[str, AppTool]:
        return {t.name: t for t in self.tools if may_write or not t.asks}

    def wanted(self, may_write: bool) -> tuple[str, ...]:
        return self.scopes + (self.write_scopes if may_write else ())


GOOGLE: dict[str, Any] = {"authorize_url": "https://accounts.google.com/o/oauth2/v2/auth", "token_url": "https://oauth2.googleapis.com/token",
          "revoke_url": "https://oauth2.googleapis.com/revoke", "pkce": True, "extra": {"access_type": "offline", "prompt": "consent"}}
SCOPE = "https://www.googleapis.com/auth/"

APPS: dict[str, App] = {app.id: app for app in (
    App("slack", "Slack", "https://mcp.slack.com/mcp", "https://slack.com/oauth/v2_user/authorize", "https://slack.com/api/oauth.v2.user.access",
        "https://slack.com/api/auth.revoke", ("search:read.public", "channels:history"), ("chat:write",), (
            AppTool("slack_search_public", "Search messages in public Slack channels.", {
                "keywords": WORDS, "filters": {**TEXT, "description": "for example in:<#C123> after:2026-12-01"}, "limit": _count(20)}, ("keywords",)),
            AppTool("slack_search_channels", "Find a public Slack channel and its ID by name or topic.", {"keywords": WORDS, "limit": _count(20)}, ("keywords",)),
            AppTool("slack_read_channel", "Read the newest messages of one Slack channel.", {"channel_id": IDENT, "limit": _count(50)}, ("channel_id",)),
            AppTool("slack_read_thread", "Read one Slack thread.", {"channel_id": IDENT, "message_ts": IDENT, "limit": _count(50)}, ("channel_id", "message_ts")),
            AppTool("slack_send_message", "Prepare a Slack message. The person must approve it before it is sent.", {
                "channel_id": IDENT, "message": BODY, "thread_ts": IDENT}, ("channel_id", "message"), asks="Send this Slack message?"),
        ), pkce=False),  # Slack allows PKCE only for some apps; this is a confidential client with a one-time state
    App("gmail", "Gmail", "https://gmailmcp.googleapis.com/mcp/v1", **GOOGLE, scopes=(f"{SCOPE}gmail.readonly",), write_scopes=(f"{SCOPE}gmail.compose",), tools=(
        AppTool("search_threads", "Search the person's Gmail threads. Use Gmail search words, for example from:a@b.com after:2026/12/01.", {
            "query": TEXT, "pageSize": _count(20)}, ("query",)),
        AppTool("get_thread", "Read one Gmail thread by its ID.", {"threadId": IDENT}, ("threadId",)),
        AppTool("create_draft", "Prepare a Gmail draft. The person must approve it before it is saved.", {
            "to": MAILS, "cc": MAILS, "subject": TEXT, "body": BODY}, ("to", "subject", "body"), asks="Save this Gmail draft?"),
        AppTool("send_message", "Prepare an e-mail. The person must approve it before it is sent.", {
            "to": MAILS, "cc": MAILS, "subject": TEXT, "body": BODY}, ("to", "subject", "body"), asks="Send this e-mail?"))),
    App("calendar", "Google Calendar", "https://calendarmcp.googleapis.com/mcp/v1", **GOOGLE,
        scopes=(f"{SCOPE}calendar.calendarlist.readonly", f"{SCOPE}calendar.events.readonly"), write_scopes=(f"{SCOPE}calendar.events",), tools=(
            AppTool("list_events", "List calendar events between two times.", {
                "startTime": TIME, "endTime": TIME, "timeZone": ZONE, "fullText": TEXT, "pageSize": _count(30)}, ("startTime", "endTime")),
            AppTool("search_events", "Search the person's calendar by meaning.", {"query": TEXT, "pageSize": _count(20)}, ("query",)),
            AppTool("create_event", "Prepare a calendar event. The person must approve it before it is made. Guests get an invitation.", {
                "summary": TEXT, "startTime": TIME, "endTime": TIME, "timeZone": ZONE, "location": TEXT, "description": BODY,
                "attendees": {"type": "array", "maxItems": 10, "items": {
                    "type": "object", "properties": {"email": MAIL}, "required": ["email"], "additionalProperties": False}}},
                    ("summary", "startTime", "endTime"), asks="Make this calendar event?"))),
)}
