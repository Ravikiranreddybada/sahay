"""MCP client hub: the agent's single gateway to every MCP server.

Responsibilities (each one is a bug I would otherwise debug in production):
* discovery  - list tools from each server at startup, build the tool catalog the LLM sees
* scoping    - strip `user_id` / `idempotency_key` from schemas; inject them per call
* authz      - per-intent tool allow-list, so a claims question cannot reach cancel_order
* timeouts   - every call is bounded; a hung downstream never hangs a user turn
* idempotency- write keys derived from (thread, tool, canonical args): a retried or
               re-planned write is a replay, not a second booking
* tracing    - one span per call with args, latency and status
* sanitising - tool output is untrusted data (indirect prompt injection)
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any

from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

from ..llm.base import ToolSpec
from ..obs import metrics
from ..obs.tracing import span
from ..reliability.breaker import CircuitBreaker
from ..reliability.bulkhead import Bulkhead
from ..reliability.deadline import bounded_timeout, current_deadline
from . import client_records
from .scope import org_meta
from .servers import SERVERS

MAX_CLIENT_BREAKERS = 2048
CLIENT_CALLS = 6  # calls one live client may have open for each server; the 32 places are shared by all
LIVE_TIMEOUT_S = client_records.CALL_S + 2  # the reader stops first and says why
INJECTED = {"user_id", "idempotency_key", "org_id"}
_TRACEPARENT = __import__("re").compile(r"^00-[0-9a-f]{32}-[0-9a-f]{16}-0[01]$")


def trace_headers(traceparent: str | None) -> dict[str, str]:
    """Return only a syntactically valid W3C trace context header."""
    return {"traceparent": traceparent} if traceparent and _TRACEPARENT.fullmatch(traceparent) else {}


def safe_tool_error(message: str) -> str:
    """Preserve safe domain errors while preventing arbitrary tool text from escaping."""
    normalized = message.casefold()
    import re

    if match := re.search(r"no order\s+(ord-?\d+)\s+found", message, re.I):
        return f"No order {match.group(1).upper()} found on your account."
    if match := re.search(r"no child named\s+([A-Za-z][A-Za-z .'-]*?)\s+on your account", message, re.I):
        return f"No child named {match.group(1).strip()} on your account."
    if "changed while cancelling" in normalized:
        return "The order changed while cancelling. Please check its latest status."
    if "no appointment" in normalized:
        return "No appointment with that number was found on your account."
    if "was just taken" in normalized or "consultation slot is unavailable" in normalized or re.search(r"slot \S+ does not exist", normalized):
        return "That slot is not available. Please choose another slot."
    if "not on your current medicine list" in normalized:
        return "That medicine is not on your current medicine list, so a refill cannot be requested here."
    if "already cancelled" in normalized:
        return "This order is already cancelled."
    if "already" in normalized and "can no longer be cancelled" in normalized:
        return "This order can no longer be cancelled. Unopened items may be returned within 7 days of delivery."
    if "no lab booking" in normalized:
        return "No lab booking with that identifier was found on your account."
    if "no claim" in normalized:
        return "No claim with that identifier was found on your account."
    if "no child profile found" in normalized:
        return "No child profile is available. Add a child profile to start the vaccination journey."
    if message in client_records.SAID:
        return message
    if "no health records on this account yet" in normalized:
        return "There are no health records on this account yet. You can add sample records on the Health page."
    if "no family member" in normalized:
        return "No family member with that name is available in this account."
    if "consent" in normalized and "expired" in normalized:
        return "The required family member consent has expired. Ask them to renew it in the app."
    if "consent" in normalized:
        return "The required family member consent is unavailable. Ask them to review it in the app."
    return "the service is temporarily unavailable"

# Least privilege per intent. The planner only ever sees these tools.
INTENT_TOOLS: dict[str, list[str]] = {
    "order_status": ["get_order_status", "list_recent_orders"],
    "refund_cancel": ["get_order_status", "list_recent_orders", "cancel_order"],
    "lab_booking": ["get_lab_report_status", "search_lab_tests"],
    "consult_booking": ["search_doctor_slots", "book_consultation", "list_appointments", "get_reschedule_options", "cancel_appointment",
                        "reschedule_appointment"],
    "claim_status": ["get_claim_status", "list_claims", "find_network_hospitals"],
    "vaccination_journey": ["get_vaccination_schedule", "set_vaccination_reminder", "list_reminders"],
    "surgery_journey": ["get_surgery_journey", "get_surgery_checklist", "find_network_hospitals"],
    "health_records": ["get_medication_list", "check_medication_safety", "get_lab_trends", "get_visit_brief",
                       "list_care_members", "revoke_care_access", "request_refill"],
}


@dataclass
class ToolResult:
    tool: str
    server: str
    args: dict[str, Any]
    result: dict[str, Any] | None
    error: str | None
    latency_ms: float
    ref: str

    def to_dict(self) -> dict[str, Any]:
        return {"tool": self.tool, "server": self.server, "args": self.args, "result": self.result, "error": self.error, "latency_ms": self.latency_ms, "ref": self.ref}


class MCPHub:
    def __init__(self, call_timeout_s: float = 5.0) -> None:
        self.timeout = call_timeout_s
        self.clients: dict[str, Client] = {}
        self._bulkheads = {name: Bulkhead(32) for name in SERVERS}
        self._breakers = {name: CircuitBreaker(f"mcp:{name}", failure_threshold=3) for name in SERVERS}
        self._client_guards: dict[str, tuple[CircuitBreaker, Bulkhead]] = {}
        self.tools: dict[str, ToolSpec] = {}
        self._org_scoped: set[str] = set()  # tools whose data belongs to one organisation
        self._ready = asyncio.Event()
        self._stop = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._error: BaseException | None = None

    def _guards(self, server: str) -> tuple[CircuitBreaker, Bulkhead | None]:
        """A live client has its own breaker and its own places: its slow record system must not stop another client."""
        org = client_records.live_org()
        if org is None:
            return self._breakers[server], None
        key = f"{server}:{org}"
        guards = self._client_guards.pop(key, None) or (CircuitBreaker(f"mcp:{key}", failure_threshold=3), Bulkhead(CLIENT_CALLS))
        self._client_guards[key] = guards
        if len(self._client_guards) > MAX_CLIENT_BREAKERS:
            self._client_guards.pop(next(iter(self._client_guards)))
        return guards

    async def _send(self, server: str, tool: str, payload: dict[str, Any], own: Bulkhead | None) -> Any:
        async with own or contextlib.nullcontext(), self._bulkheads[server]:
            return await self.clients[server].call_tool(tool, payload, meta=org_meta())

    async def start(self) -> None:
        # MCP clients hold anyio cancel scopes that must be entered and exited by the *same*
        # task. One owner task keeps the connections for the hub's whole life, so callers
        # (FastAPI lifespan, pytest fixtures) may start and stop from different tasks.
        self._task = asyncio.create_task(self._own_connections())
        await self._ready.wait()
        if self._error:
            raise self._error

    async def _own_connections(self) -> None:
        try:
            async with AsyncExitStack() as stack:
                await self._connect(stack)
                self._ready.set()
                await self._stop.wait()
        except BaseException as e:  # surface startup failures to start()
            self._error = e
            self._ready.set()

    async def _connect(self, stack: AsyncExitStack) -> None:
        for name, server in SERVERS.items():
            # Prod: each server is its own service; point the hub at it by URL. The hub
            # authenticates with a service token (the server trusts the hub's user_id).
            url = os.environ.get(f"SAHAY_MCP_{name.upper()}_URL")
            target: Any = server
            if url:
                # The current value is always preferred; services accept the
                # previous value during the configured rotation overlap.
                token = os.environ.get(f"SAHAY_MCP_{name.upper()}_TOKEN") or os.environ.get("SAHAY_MCP_TOKEN")
                from ..obs.logging import _context

                headers = {"X-Sahay-Service": name, **trace_headers(_context.get().get("traceparent"))}
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                http = create_mcp_http_client(headers=headers)
                target = streamable_http_client(url, http_client=await stack.enter_async_context(http))
            client = await stack.enter_async_context(Client(target))
            self.clients[name] = client
            listed = await client.list_tools()
            for t in listed.tools:
                schema = json.loads(json.dumps(t.input_schema))
                props = schema.get("properties", {})
                if "org_id" in props:
                    self._org_scoped.add(t.name)
                for k in INJECTED:
                    props.pop(k, None)
                schema["required"] = [r for r in schema.get("required", []) if r not in INJECTED]
                ann = t.annotations
                ro = getattr(ann, "read_only_hint", getattr(ann, "readOnlyHint", True)) if ann else True
                writes = ro is False
                self.tools[t.name] = ToolSpec(name=t.name, description=t.description or "", input_schema=schema, server=name, writes=writes)

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            await self._task

    def tools_for(self, intent: str, read_only: bool = False, org: dict[str, Any] | None = None) -> list[ToolSpec]:
        allowed = [n for n in INTENT_TOOLS.get(intent, []) if org is None or n in org["tools"]]
        return [self.tools[n] for n in allowed if n in self.tools and not (read_only and self.tools[n].writes)]

    @staticmethod
    def idempotency_key(user_id: str, thread_id: str, tool: str, args: dict[str, Any]) -> str:
        # INC-011: the key used to be (thread, tool, args). thread_id comes from the client, so
        # two users on the same thread id got each other's write results back as "replays".
        canon = json.dumps(args, sort_keys=True, default=str)
        return hashlib.sha256(f"{user_id}|{thread_id}|{tool}|{canon}".encode()).hexdigest()[:32]

    async def call(self, tool: str, args: dict[str, Any], *, user_id: str, thread_id: str,
                   org: dict[str, Any] | None = None) -> ToolResult:
        spec = self.tools.get(tool)
        ref = f"tool:{tool}"
        if spec is None:
            return ToolResult(tool, "?", args, None, f"unknown tool {tool}", 0.0, ref)
        clean = {k: v for k, v in args.items() if k not in INJECTED}
        if org is not None and tool not in org["tools"]:  # checked again here: the planner's list is not the only guard
            return ToolResult(tool, spec.server, clean, None, "this service is not switched on for this organisation", 0.0, ref)
        payload = {**clean, "user_id": user_id}
        if tool in self._org_scoped:
            payload["org_id"] = org["id"] if org else "default"
        if spec.writes:
            payload["idempotency_key"] = self.idempotency_key(user_id, thread_id, tool, clean)
        with span(f"tool.{tool}", kind="tool", server=spec.server, args=clean, writes=spec.writes) as sp:
            breaker, own = self._guards(spec.server)
            if not breaker.allow():
                metrics.TOOL_CALLS.labels(spec.server, tool, "breaker_open").inc()
                return ToolResult(tool, spec.server, clean, None, "the service is temporarily unavailable", 0.0, ref)
            try:
                timeout = bounded_timeout(
                    configured=LIVE_TIMEOUT_S if client_records.live_org() else self.timeout,
                    deadline=current_deadline(),
                    now=asyncio.get_running_loop().time(),
                    minimum=0.05,
                )
                if timeout is None:
                    raise TimeoutError("insufficient turn deadline for tool call")
                res = await asyncio.wait_for(self._send(spec.server, tool, payload, own), timeout=timeout)  # the wait for a place counts too
            except TimeoutError:
                breaker.record_failure()
                metrics.TOOL_CALLS.labels(spec.server, tool, "timeout").inc()
                sp.status = "error"
                sp.set(error="timeout")
                return ToolResult(tool, spec.server, clean, None, "the service is slow to respond right now", sp.duration_ms, ref)
            except Exception as exc:
                breaker.record_failure()
                metrics.TOOL_CALLS.labels(spec.server, tool, "error").inc()
                sp.status = "error"
                sp.set(error=type(exc).__name__)
                return ToolResult(tool, spec.server, clean, None, safe_tool_error(str(exc)), sp.duration_ms, ref)
            if getattr(res, "is_error", False):
                msg = " ".join(getattr(c, "text", "") for c in res.content).strip() or "tool error"
                msg = msg.split(f"Error executing tool {tool}: ", 1)[-1]
                safe_msg = safe_tool_error(msg)
                if safe_msg == "the service is temporarily unavailable":
                    breaker.record_failure()
                else:
                    breaker.record_success(sp.duration_ms / 1000)
                metrics.TOOL_CALLS.labels(spec.server, tool, "error").inc()
                sp.status = "error"
                sp.set(error=type(res).__name__)
                return ToolResult(tool, spec.server, clean, None, safe_msg, sp.duration_ms, ref)
            data = res.structured_content
            if data is None:
                text = " ".join(getattr(c, "text", "") for c in res.content)
                try:
                    data = json.loads(text)
                except json.JSONDecodeError:
                    data = {"text": text}
            if isinstance(data, dict) and set(data) == {"result"} and isinstance(data["result"], dict):
                data = data["result"]
            metrics.TOOL_CALLS.labels(spec.server, tool, "ok").inc()
            breaker.record_success(sp.duration_ms / 1000)
            sp.set(result=data)
            return ToolResult(tool, spec.server, clean, data, None, sp.duration_ms, ref)
