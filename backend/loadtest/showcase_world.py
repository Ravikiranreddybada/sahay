"""The made-up outside world of the showcase: a hospital, a medicine source, Slack, Gmail, Calendar, an AI model,
an e-mail provider and a receiver of webhooks. All of it runs inside the API process, so nothing leaves the computer.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from collections import deque
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from mcp.server import MCPServer

from sahay.connections.apps import APPS
from tests.fhir_server import FhirFake, lab, medicine, patient, visit
from tests.test_client_connections import _args
from tests.test_medicine_sources import DrugBankFake
from tests.test_staff_apps import Model, Outside

INDIA = ZoneInfo("Asia/Kolkata")
KEEP = 50  # rows of each list on the "outside world" page

SLACK = (("#ward-3", "Ward 3 is full. Two beds open after the 5 pm discharges."),
         ("#pharmacy", "Warfarin 5 mg stock arrives tomorrow morning."),
         ("#front-desk", "Dr Rao starts the cardiology clinic 30 minutes late today."))
GMAIL = (("ravi@supplies.test", "Delivery time", "The delivery meeting moves to 4 pm. Please confirm."),
         ("lab@city.test", "Lab machine", "The HbA1c machine works again after the service."),
         ("hr@city.test", "Night duty", "The night duty list for next week is ready."))
CALENDAR = (("10:00", "Ward round, Ward 3"), ("14:00", "Medicine safety review"), ("16:00", "Delivery meeting with Ravi"))
_SMALL = frozenset("a an and any are about did do does for from have in is it me my of on or our please slack gmail mail email say tell that the "
                   "there this to today was were what when which who will with write wrote you your calendar message messages".split())
FOUND = "What the tools returned"


def now() -> str:
    return datetime.now(INDIA).strftime("%H:%M:%S")


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.casefold()) if len(w) > 2 and w not in _SMALL][:6]


def _search(rows: tuple[tuple[str, ...], ...], asked: list[str]) -> str:
    """Rows with one of the words. Each starts with a mark, so the made-up model can repeat exactly what it read."""
    stems = [w.casefold().rstrip("s") for w in asked]
    hits = [" - ".join(row) for row in rows if any(stem in " ".join(row).casefold() for stem in stems)]
    return "\n".join(f"* {hit}" for hit in hits) or "Nothing found."


class World:
    def __init__(self) -> None:
        self.mails: deque[dict[str, Any]] = deque(maxlen=KEEP)
        self.hooks: deque[dict[str, Any]] = deque(maxlen=KEEP)
        self.sent: deque[dict[str, Any]] = deque(maxlen=KEEP)
        self.reads: deque[dict[str, str]] = deque(maxlen=KEEP)
        self.hook_secrets: list[str] = []
        self.hospital, self.drugbank, self._oauth = FhirFake(), DrugBankFake(), Outside()
        self.hospital.data = _records()
        self.apps = {"slack": self._slack(), "gmail": self._gmail(), "calendar": self._calendar()}

    # ------------------------------------------------------------ addresses that a client typed
    def answer(self, request: httpx.Request) -> httpx.Response:
        host = request.headers["host"]
        if host == "hooks.city.test":
            return self._hook(request)
        if host == "slack.com":
            self._oauth.scope = " ".join(APPS["slack"].wanted(True))
            return self._oauth.oauth(request)
        if host == "oauth2.googleapis.com":
            self._oauth.scope = " ".join({*APPS["gmail"].wanted(True), *APPS["calendar"].wanted(True)})
            return self._oauth.oauth(request)
        if host == "api.drugbank.com":
            self.reads.append({"at": now(), "what": f"Medicine source: {request.url.path}"})
            return self.drugbank(request)
        if host in {"records.test", "sign-in.test"}:
            self.reads.append({"at": now(), "what": f"Hospital records: {request.method} {request.url.path}"})
            return self.hospital(request)
        return httpx.Response(404)

    def _hook(self, request: httpx.Request) -> httpx.Response:
        """A receiver must check the signature before it trusts a message. This one does."""
        name, at, mark = (request.headers[f"webhook-{x}"] for x in ("id", "timestamp", "signature"))
        signed = f"{name}.{at}.".encode() + request.content
        keys = [base64.b64decode(s.removeprefix("whsec_")) for s in self.hook_secrets]
        good = any(hmac.compare_digest(mark, "v1," + base64.b64encode(hmac.new(k, signed, hashlib.sha256).digest()).decode()) for k in keys)
        self.hooks.append({"at": now(), "body": request.content.decode(), "signature": good})
        return httpx.Response(204 if good else 401)

    def post_mail(self, request: httpx.Request) -> httpx.Response:
        letter = json.loads(request.content)
        self.mails.append({"at": now(), "to": letter["to"][0], "subject": letter["subject"], "text": letter["text"]})
        return httpx.Response(200, json={"id": f"mail-{len(self.mails)}"})

    # ------------------------------------------------------------ staff apps
    def _done(self, app: str, to: str, text: str) -> str:
        self.sent.append({"at": now(), "app": app, "to": to, "text": text})
        return "ok"

    def _slack(self) -> MCPServer:
        server = MCPServer("slack")

        @server.tool()
        def slack_search_public(keywords: list[str], filters: str = "", limit: int = 20) -> str:
            return _search(SLACK, keywords)

        @server.tool()
        def slack_send_message(channel_id: str, message: str, thread_ts: str = "") -> str:
            return self._done("Slack", channel_id, message)

        return server

    def _gmail(self) -> MCPServer:
        server = MCPServer("gmail")

        @server.tool()
        def search_threads(query: str, pageSize: int = 20) -> str:
            return _search(GMAIL, query.split())

        @server.tool()
        def send_message(to: list[str], subject: str, body: str, cc: list[str] | None = None) -> str:
            return self._done("Gmail", ", ".join(to), f"{subject}: {body}")

        return server

    def _calendar(self) -> MCPServer:
        server = MCPServer("calendar")

        @server.tool()
        def list_events(startTime: str, endTime: str, timeZone: str = "", fullText: str = "", pageSize: int = 30) -> str:
            return "\n".join(f"* {at} {what}" for at, what in CALENDAR)

        @server.tool()
        def create_event(summary: str, startTime: str, endTime: str, timeZone: str = "", location: str = "", description: str = "",
                         attendees: list[dict[str, str]] | None = None) -> str:
            return self._done("Google Calendar", startTime.replace("T", " "), summary)

        return server


# ---------------------------------------------------------------- the made-up AI model
def _question(body: dict[str, Any]) -> tuple[str, str]:
    text = "\n".join(p.get("text", "") for p in body["contents"][-1]["parts"])
    question, _, found = text.partition(FOUND)
    return question.strip(), found


def _choose(question: str, offered: set[str]) -> dict[str, Any] | None:
    """The tool a real model would choose, by fixed words."""
    low, day = question.casefold(), datetime.now(INDIA).date()
    said = re.split(r"\bthat\b|:", question, maxsplit=1)[-1].strip() or question
    address = re.search(r"[^\s,;<>]+@[^\s,;<>]+\.\w+", question)
    if re.search(r"\b(tell|send|write|reply)\b", low):
        if re.search(r"\b(slack|ward|channel|pharmacy)\b|#", low):
            wish = "slack_send_message", {"channel_id": "C0PHARMACY" if "pharmacy" in low else "C0WARD3", "message": said}
        else:
            wish = "send_message", {"to": [address[0].rstrip(".") if address else "ravi@supplies.test"], "subject": "Delivery meeting", "body": said}
    elif re.search(r"\b(add|create|make|schedule|plan)\b", low):
        when = f"{day + timedelta(days=1)}T10:"
        wish = "create_event", {"summary": said, "startTime": when + "00:00", "endTime": when + "30:00", "timeZone": "Asia/Kolkata"}
    elif re.search(r"\b(calendar|events?|agenda|my day|meetings)\b", low):
        wish = "list_events", {"startTime": f"{day}T00:00:00", "endTime": f"{day}T23:59:00", "timeZone": "Asia/Kolkata"}
    elif re.search(r"\b(mails?|e-?mails?|gmail|delivery|meeting|ravi|duty)\b", low):
        wish = "search_threads", {"query": " ".join(words(question)) or "meeting"}
    else:
        wish = "slack_search_public", {"keywords": words(question) or ["ward"]}
    return {"name": wish[0], "args": wish[1]} if wish[0] in offered else None


def think(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    if body.get("toolConfig", {}).get("functionCallingConfig", {}).get("mode") == "ANY":  # the owner's connection test
        tool = body["tools"][0]["functionDeclarations"][0]
        return Model.reply({"functionCall": {"name": tool["name"], "args": _args(tool["parametersJsonSchema"])}})
    question, found = _question(body)
    if found:
        lines = re.findall(r"^\* (.+)$", found, re.M)
        return Model.reply({"text": "I found this:\n" + "\n".join(lines) if lines else "I found nothing about that."})
    offered = {f["name"] for t in body.get("tools", []) for f in t["functionDeclarations"]}
    call = _choose(question, offered)
    return Model.reply({"functionCall": call} if call else {"text": "Sign in to that app first, then ask again."})


# ---------------------------------------------------------------- the made-up hospital records
def _records() -> dict[str, list[dict[str, Any]]]:
    today = datetime.now(INDIA)
    soon = (today + timedelta(days=5)).strftime("%Y-%m-%dT05:30:00Z")
    ago = [(today - timedelta(days=d)).strftime("%Y-%m-%d") for d in (200, 20)]
    return {
        "Patient": [patient("p1", "Suresh Iyer", "MRN-1001"), {**patient("p2", "Meera Nair", "MRN-1002"), "birthDate": "1974-08-19", "gender": "female"}],
        "MedicationRequest": [medicine("m1", "Warfarin 5 mg"), medicine("m2", "Aspirin 75 mg tablet"), medicine("m3", "Lipitor 10 mg"),
                              medicine("m4", "Lipitor 10 mg", patient="p2")],
        "Observation": [lab("o1", "4548-4", 7.1, "%", ago[0], high=5.7), lab("o2", "4548-4", 7.9, "%", ago[1], high=5.7),
                        lab("o3", "4548-4", 5.4, "%", ago[1], patient="p2", high=5.7)],
        "Appointment": [visit("a1", soon), visit("a2", soon, patient="p2")],
    }
