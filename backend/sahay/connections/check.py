"""The "Test" button: one small real call with fixed text. It never sends patient data."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

from ..llm.base import LLM, LLMError, ToolSpec
from .ai import Http, adapter
from .app_sign_in import exchange
from .apps import APPS
from .fhir import FhirServer
from .medicines import SOURCES
from .outbound import OutboundError, outbound
from .store import Connection

log = logging.getLogger("sahay.connections")

REASONS = {
    "auth": "The provider refused this key. Check the key and add it again.",
    "model": "This key cannot use the chosen model. Choose another model.",
    "quota": "The key works, but its limit at the provider is used up.",
    "request": "The provider refused the test request.",
    "unavailable": "The provider did not answer. Try the test again in a minute.",
}
_TOOL = ToolSpec("emit_test", "Return the word that the user gives you.",
                 {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"]})


@dataclass(frozen=True)
class Outcome:
    passed: bool
    detail: str


async def _ask(provider: LLM, model: str) -> bool:
    """The same kind of call that a real answer needs, so a model that cannot do it is not switched on."""
    reply: Any = await provider.generate(
        model=model, system="You test a connection.", messages=[{"role": "user", "content": "The word is ready."}], tools=[_TOOL],
        tool_choice={"type": "tool", "name": _TOOL.name}, max_tokens=300, task="connection_test")
    return any(call.name == _TOOL.name for call in reply.tool_calls)


async def test_ai(conn: Connection, secret: str, http: Http) -> Outcome:
    provider = adapter(conn.provider, secret, http)
    for model in dict.fromkeys((conn.config["fast"], conn.config["smart"])):
        try:
            if not await _ask(provider, model):
                return Outcome(False, f"{model} answered, but not in the form that Sahay needs. Choose another model.")
        except LLMError as exc:
            return Outcome(False, REASONS[exc.kind])
        except Exception as exc:  # noqa: BLE001 - never show or store what a provider library says
            log.warning("connection test failed: %s", type(exc).__name__)
            return Outcome(False, REASONS["unavailable"])
    return Outcome(True, "The key and the models work.")


SERVICE_REASONS = {
    "address": "This address is not a public https address.",
    "auth": "The service refused this sign-in. Check the key, the client ID and the permissions.",
    "missing": "Nothing answers at this address. Check it.",
    "refused": "The service refused the request. Check the address and the client ID.",
    "limit": "The service works, but its limit is used up.",
    "answer": "The service answered in a form that Sahay cannot read.",
    "unavailable": "The service did not answer. Try the test again in a minute.",
}
CHECK_S = 15.0


def _test_service(conn: Connection, secret: str) -> Outcome:
    deadline = time.monotonic() + CHECK_S
    try:
        service = (FhirServer(conn, secret, outbound(), deadline) if conn.kind == "records"
                   else SOURCES[conn.provider](conn, secret, outbound(), deadline))
        works = service.check()
    except OutboundError as exc:
        return Outcome(False, SERVICE_REASONS[exc.kind])
    except Exception as exc:  # noqa: BLE001 - never show or store what a library says about a key
        log.warning("connection test failed: %s", type(exc).__name__)
        return Outcome(False, SERVICE_REASONS["answer"])
    return Outcome(True, "The sign-in works and the service answers.") if works else Outcome(False, SERVICE_REASONS["answer"])


def _test_app(conn: Connection, secret: str, redirect_uri: str) -> Outcome:
    """Ask for a token with a code that cannot work. A known app is told that the code is wrong; an unknown app is told so."""
    form = {"grant_type": "authorization_code", "code": "sahay-connection-test", "redirect_uri": redirect_uri}
    try:
        error = str(exchange(APPS[conn.provider], conn.config["client_id"], secret, form, conn.key).get("error", ""))
    except OutboundError as exc:
        return Outcome(False, SERVICE_REASONS[exc.kind])
    if error in {"invalid_grant", "invalid_code"}:
        return Outcome(True, "The client ID and the secret are correct. Switch it on, then staff can sign in.")
    if error in {"redirect_uri_mismatch", "bad_redirect_uri"}:
        return Outcome(False, f"Add this redirect address to your OAuth app: {redirect_uri}")
    return Outcome(False, "The service does not accept this client ID and secret. Check both.")


async def run(conn: Connection, secret: str, http: Http, redirect_uri: str = "") -> Outcome:
    if conn.provider in APPS:
        return await asyncio.to_thread(_test_app, conn, secret, redirect_uri)
    if conn.kind == "ai":
        return await test_ai(conn, secret, http)
    if conn.kind in {"records", "medicines"}:
        return await asyncio.to_thread(_test_service, conn, secret)
    return Outcome(False, "This service cannot be tested yet.")
