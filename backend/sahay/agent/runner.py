"""Runs and resumes turns of the agent graph."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, nullcontext, suppress
from typing import Any

from langgraph.types import Command

from ..channels.ownership import action_hash
from ..llm.offline_llm import score_intents
from ..obs import metrics
from ..obs.tracing import start_trace, trace_call
from ..reliability.budget import set_budget_context
from ..reliability.bulkhead import should_shed
from ..reliability.cache import CACHEABLE_INTENTS
from ..reliability.deadline import set_deadline
from ..safety.consent import CONSENT_REQUIRED_TEXT
from ..safety.pii import redact
from ..safety.triage import EMERGENCY_MESSAGES, HELPLINES, triage
from ..tenancy.catalog import DEFAULT_ORG
from ..tenancy.live import is_live
from ..tenancy.settings import turn_context
from .deps import Deps, cache_tenant
from .graph import build_graph
from .texts import DEGRADED_TEXT

log = logging.getLogger("sahay.agent")


def shares_answer(text: str) -> bool:
    """Can one answer serve everybody who asks this? Only then does a second person wait for the first answer.

    A personal question must never wait: a slow record system would make each patient stand in one line."""
    if not text.strip() or triage(text).emergency:
        return False
    scores = score_intents(text)
    return not scores or max(scores, key=lambda intent: scores[intent]) in CACHEABLE_INTENTS


class Agent:
    """Service facade used by the API and the eval runner."""

    consent_gate: Any | None = None  # DisclaimerGate; installed by the factory
    client_gate: Any | None = None  # ClientGate on a live deployment
    # also installed by the factory
    db_pool: Any
    flags: Any
    consent_grants: Any
    whatsapp_ownership: Any
    demo_accounts: Any
    document_intake: Any
    event_exporter: Any

    def __init__(self, deps: Deps, checkpointer: Any | None = None) -> None:
        self.deps = deps
        self.graph = build_graph(deps, checkpointer)
        # One turn at a time per thread. Two concurrent turns on one thread (double-tap, two
        # tabs) both read the same checkpoint and the second write silently drops the first
        # turn's messages and pending confirmation. With Redis the lock spans every worker and
        # replica; the timeout frees a thread whose holder died mid-turn.
        self._locks: dict[str, asyncio.Lock] = {}
        self.redis: Any | None = None
        self.admission: Any | None = None
        self.active_turns = 0
        self._shadow_tasks: set[asyncio.Task[Any]] = set()

    def _lock(self, key: str) -> Any:
        if self.redis is not None:
            return self.redis.lock(f"sahay:turn:{key}", timeout=30, blocking_timeout=5)
        if len(self._locks) > 10_000:  # drop idle locks; never one that is held
            self._locks = {k: v for k, v in self._locks.items() if v.locked()}
        return self._locks.setdefault(key, asyncio.Lock())

    async def _pending(self, config: dict[str, Any]) -> dict[str, Any] | None:
        st = await self.graph.aget_state(config)
        for t in st.tasks or []:
            for intr in getattr(t, "interrupts", []) or []:
                return intr.value
        return None

    @staticmethod
    def thread_key(user_id: str, thread_id: str) -> str:
        """Build the user-scoped checkpoint key used by every turn operation."""
        if ":" not in user_id:
            return f"{user_id}:{thread_id}"
        import base64

        return f"~{base64.urlsafe_b64encode(user_id.encode()).decode().rstrip('=')}:{thread_id}"

    async def has_pending(self, user_id: str, thread_id: str) -> bool:
        """Report whether this user's thread is paused for confirmation."""
        config = {"configurable": {"thread_id": self.thread_key(user_id, thread_id)}}
        return await self._pending(config) is not None

    @asynccontextmanager
    async def _turn_lock(self, key: str) -> AsyncIterator[tuple[bool, asyncio.Event, list[asyncio.Task[Any]]]]:
        lock = self._lock(key)
        lost = asyncio.Event()
        active: list[asyncio.Task[Any]] = []
        if self.redis is None:
            async with lock:
                yield True, lost, active
            return

        from redis.exceptions import LockError, LockNotOwnedError

        try:
            acquired = await lock.acquire()
        except LockError:
            acquired = False
        if not acquired:
            yield False, lost, active
            return

        async def renew() -> None:
            while True:
                await asyncio.sleep(lock.timeout / 3)
                try:
                    await lock.extend(lock.timeout, replace_ttl=True)
                except Exception as exc:
                    log.warning("Turn lock renewal failed: %s", type(exc).__name__)
                    lost.set()
                    if active:
                        active[0].cancel()
                    return

        renewal = asyncio.create_task(renew())
        try:
            yield True, lost, active
        finally:
            renewal.cancel()
            with suppress(asyncio.CancelledError):
                await renewal
            try:
                await lock.release()
            except LockNotOwnedError:
                metrics.ADMISSION.labels("lock_not_owned").inc()
            except Exception:
                log.exception("Turn lock release failed")

    async def stream_turn(self, *, user_id: str, thread_id: str, message: str | None = None,
                          resume: dict[str, Any] | None = None, org_id: str = DEFAULT_ORG) -> AsyncIterator[dict[str, Any]]:
        async with self._turn_lock(self.thread_key(user_id, thread_id)) as (locked, lost, active):
            if not locked:
                yield {"type": "final", "result": {"status": "busy", "answer": "Sahay is handling this conversation. Please retry in a moment.",
                                                        "intent": "system_busy", "citations": [], "grounded": True, "degraded": True}}
                return
            if message and not resume and self.consent_gate is not None:
                # Emergencies are never gated: the deterministic triage answer must always reach the user.
                if not triage(redact(message[:2000]).text).emergency and await self.consent_gate.blocks(user_id):
                    yield {"type": "final", "result": {
                        "status": "consent_required", "pending_action": None, "answer": CONSENT_REQUIRED_TEXT,
                        "intent": "consent_required", "citations": [], "grounded": True, "thread_id": thread_id,
                    }}
                    return
            if message and not resume:
                ratio = getattr(self, "active_turns", 0) / max(1, self.deps.settings.max_inflight_turns)
                quick_intent = triage(redact(message[:2000]).text)
                if not quick_intent.emergency:
                    scores = score_intents(redact(message[:2000]).text)
                    likely = max(scores, key=lambda k: scores[k]) if scores else "policy_faq"
                    if should_shed(likely, pressure=ratio):
                        yield {"type": "final", "result": {
                            "status": "answered", "pending_action": None,
                            "answer": "I’m handling a high volume of requests. Please try again shortly.",
                            "intent": likely, "citations": [], "grounded": True, "degraded": True,
                        }}
                        return
            admission = self.admission
            if admission is None:  # direct unit construction; factory always installs one.
                from ..reliability.admission import AdmissionController

                admission = self.admission = AdmissionController(self.deps.settings.max_inflight_turns)
            def admission_lost() -> None:
                lost.set()
                if active:
                    active[0].cancel()

            emergency = bool(message) and triage(redact((message or "")[:2000]).text).emergency
            async with self._slots(admission, None if emergency else org_id, admission_lost) as admitted:
                if not admitted:
                    metrics.ADMISSION.labels("rejected").inc()
                    yield {"type": "final", "result": {"status": "busy", "answer": "Sahay is handling many requests. Please retry in a moment.",
                                                            "intent": "system_busy", "citations": [], "grounded": True, "degraded": True}}
                    return
                if lost.is_set():
                    yield {"type": "final", "result": {"status": "busy", "answer": "The conversation was interrupted. Please retry in a moment.",
                                                            "intent": "system_busy", "citations": [], "grounded": True, "degraded": True}}
                    return
                metrics.ADMISSION.labels("admitted").inc()
                metrics.set_inflight(metrics.IN_FLIGHT._value.get() + 1)
                self.active_turns = getattr(self, "active_turns", 0) + 1
                stream = self._stream_turn(user_id=user_id, thread_id=thread_id, message=message, resume=resume, org_id=org_id)
                events: asyncio.Queue[tuple[str, Any]] = asyncio.Queue(maxsize=1)

                async def produce() -> None:
                    try:
                        async for event in stream:
                            await events.put(("event", event))
                    except asyncio.CancelledError:
                        if not lost.is_set():
                            raise
                        with suppress(asyncio.QueueFull):
                            events.put_nowait(("done", None))
                    except Exception as exc:
                        await events.put(("error", exc))
                    else:
                        await events.put(("done", None))

                producer = asyncio.create_task(produce())
                active.append(producer)
                try:
                    while True:
                        kind, value = await events.get()
                        if lost.is_set():
                            break
                        if kind == "done":
                            break
                        if kind == "error":
                            raise value
                        yield value
                    if lost.is_set():
                        yield {"type": "final", "result": {"status": "busy", "answer": "The conversation was interrupted. Please retry in a moment.",
                                                                "intent": "system_busy", "citations": [], "grounded": True, "degraded": True}}
                finally:
                    producer.cancel()
                    with suppress(asyncio.CancelledError):
                        await producer
                    active.clear()
                    metrics.set_inflight(max(0, metrics.IN_FLIGHT._value.get() - 1))
                    self.active_turns = max(0, getattr(self, "active_turns", 0) - 1)

    @asynccontextmanager
    async def _slots(self, admission: Any, org_id: str | None, lost: Callable[[], None], *, website: bool = False) -> AsyncIterator[bool]:
        """A place for this turn: first in the client's own limit, then in the limit of the platform."""
        from ..reliability.redis_backends import RedisAdmissionController

        shared = admission.slot(on_lease_lost=lost) if isinstance(admission, RedisAdmissionController) else admission.slot()
        if self.client_gate is None or org_id is None or not is_live(org_id):
            async with shared as admitted:
                yield admitted
            return
        async with self.client_gate.turn(org_id, on_lease_lost=lost, website=website) as allowed:
            if not allowed:
                yield False
                return
            async with shared as admitted:
                yield admitted

    @asynccontextmanager
    async def website_place(self, org_id: str) -> AsyncIterator[bool]:
        """A place for one question from a client's website: in its own share, then in the limit of the platform."""
        async with self._slots(self.admission, org_id, lambda: None, website=True) as allowed:
            yield allowed

    async def _stream_turn(self, *, user_id: str, thread_id: str, message: str | None,
                           resume: dict[str, Any] | None, org_id: str = DEFAULT_ORG) -> AsyncIterator[dict[str, Any]]:
        config = {"configurable": {"thread_id": self.thread_key(user_id, thread_id)}}
        if message is not None and await self._pending(config):
            # user typed a new message instead of answering the confirm card -> treat as decline
            async for _ in self.graph.astream(Command(resume={"approved": False}), config, stream_mode="updates"):
                pass
        if resume is not None and "action" in resume:
            # The approval was given for one specific action; never apply it to another.
            current = await self._pending(config)
            if current is None or action_hash(current) != resume["action"]:
                yield {"type": "final", "result": {
                    "status": "answered", "pending_action": None, "intent": "confirmation_expired", "citations": [],
                    "grounded": True, "thread_id": thread_id,
                    "answer": "That request changed before it was confirmed, so nothing was done. Please ask again.",
                }}
                return
        safe_input = redact((message or "")[:2000])
        emergency_turn = triage(safe_input.text).emergency
        set_budget_context(user_id, emergency=emergency_turn)
        timeout_s = self.deps.settings.edge_timeout_s if emergency_turn else self.deps.settings.turn_timeout_s
        deadline = asyncio.get_running_loop().time() + timeout_s
        set_deadline(deadline)
        # the trace stores the *redacted* message: raw Aadhaar/phone numbers never reach logs (INC-014)
        label = redact(message).text if message is not None else f"[confirm approved={bool(resume and resume.get('approved'))}]"
        with start_trace(thread_id, user_id, label) as trace:
            t0 = time.perf_counter()
            interrupted: dict[str, Any] | None = None
            try:
                org = None
                if not emergency_turn:  # an emergency needs no settings and no provider
                    async with asyncio.timeout(timeout_s):
                        # read every turn, so an agent that was just switched off cannot act
                        org = await turn_context(self.deps.sql, user_id, org_id)
                        if self.deps.clients is not None:
                            await self.deps.clients.enter(org_id)
                shared = f"{cache_tenant(org)}: {safe_input.text}" if message and not resume and shares_answer(safe_input.text) else None
                async with self.deps.cache.single_flight(shared) if shared else nullcontext():
                    async with asyncio.timeout(timeout_s):
                        payload: Any = (Command(resume=resume, update={"org": org} if org else None) if resume is not None else
                                        {"query": safe_input.text, "pii_found": safe_input.found, "user_id": user_id,
                                         "thread_id": thread_id, "deadline": deadline, "org": org})
                        async for upd in self.graph.astream(payload, config, stream_mode="updates"):
                            for node_name, val in upd.items():
                                if node_name == "__interrupt__":
                                    interrupted = val[0].value if val else {}
                                    continue
                                yield {"type": "node", "node": node_name, "route": (val or {}).get("route") if isinstance(val, dict) else None}
                                if node_name == "finalize" and (final := (val or {}).get("final")) and not final.get("choices"):
                                    # choices are drawn as cards from "final": their text must not flash first
                                    # already verified: the person need not wait for the save. "final" stays the authority.
                                    yield {"type": "text", "text": final["answer"],
                                           "whole": final.get("intent") == "emergency"}
            except Exception as exc:  # noqa: BLE001 - last line of defence: never a 500 / broken stream
                if isinstance(exc, TimeoutError):
                    result = {"status": "answered", "answer": f"I need a little more time to check that. Please try again in a moment. {HELPLINES}",
                              "intent": "system_busy", "citations": [], "grounded": True, "degraded": True, "pending_action": None}
                    result.update(thread_id=thread_id, trace_id=trace.trace_id, totals=trace.totals(), mode=self.deps.router.mode)
                    yield {"type": "final", "result": result}
                    return
                log.exception("turn failed thread=%s", thread_id)
                result = await self._failed_turn(config, user_id, thread_id, message, exc)
                result.update(thread_id=thread_id, trace_id=trace.trace_id, totals=trace.totals(), mode=self.deps.router.mode)
                trace.meta.update(intent=result["intent"], grounded=True, error=type(exc).__name__)
                metrics.REQUESTS.labels("?", "failed").inc()
                await trace_call(self.deps.traces.save, trace)
                yield {"type": "final", "result": result}
                return
            st = await self.graph.aget_state(config)
            vals = st.values
            if interrupted is not None:
                result = {"status": "needs_confirmation", "pending_action": interrupted, "answer": interrupted.get("summary"),
                          "intent": vals.get("intent"), "citations": [], "grounded": True, "degraded": bool(trace.meta.get("degraded"))}
            else:
                final = vals.get("final", {})
                status = "escalated" if final.get("handoff_ticket") else "answered"
                result = {"status": status, "pending_action": None, **final}
                metrics.REQUESTS.labels(final.get("intent", "?"), status).inc()
                metrics.LATENCY.labels(final.get("intent", "?")).observe(time.perf_counter() - t0)
            result.update(thread_id=thread_id, trace_id=trace.trace_id, totals=trace.totals(), mode=self.deps.router.mode)
            await trace_call(self.deps.traces.save, trace)
            if interrupted is None and result.get("intent") != "emergency":
                self._start_shadow(trace, str(result.get("answer", "")))
            yield {"type": "final", "result": result}

    def _start_shadow(self, trace: Any, current_answer: str) -> None:
        from .shadow import run_shadow, should_sample

        settings = self.deps.settings
        if settings.platform_live or not settings.shadow_candidate_model or not should_sample(trace.trace_id, settings.shadow_sample_rate):
            return

        async def candidate(query: str) -> str:
            from ..reliability.deadline import set_deadline

            set_deadline(None)
            response = await self.deps.router.generate(
                tier="smart", system=self.deps.prompts.get("system", ""),
                messages=[{"role": "user", "content": query}], task="shadow",
                model_override=settings.shadow_candidate_model,
            )
            return response.text

        async def persist(result: dict[str, Any]) -> None:
            trace.meta["shadow"] = {"candidate_model": settings.shadow_candidate_model, **result}
            await trace_call(self.deps.traces.save, trace)

        task = asyncio.create_task(run_shadow(current_answer, trace.query, candidate, persist))
        self._shadow_tasks.add(task)
        def completed(done: asyncio.Task[Any]) -> None:
            self._shadow_tasks.discard(done)
            if not done.cancelled() and done.exception() is not None:
                log.error("shadow evaluation persistence failed: %s", type(done.exception()).__name__)
        task.add_done_callback(completed)

    async def _failed_turn(self, config: dict[str, Any], user_id: str, thread_id: str, message: str | None,
                           exc: Exception) -> dict[str, Any]:
        """A node raised. Hand off to a human with the context packet, keep the thread usable."""
        try:
            ticket = await trace_call(self.deps.handoffs.create,
                thread_id=thread_id, user_id=user_id, priority="P2", reason=f"system_error:{type(exc).__name__}",
                packet={"last_message": redact(message).text if message else None, "error": str(exc)[:300]},
            )
        except Exception as handoff_error:
            log.error("turn failed (%s); handoff failed (%s)", type(exc).__name__, type(handoff_error).__name__)
            metrics.ESCALATIONS.labels("handoff_failed").inc()
            emergency = triage(redact(message).text if message else "")
            answer = (EMERGENCY_MESSAGES.get(emergency.category or "default", EMERGENCY_MESSAGES["default"])
                      if emergency.emergency else f"We could not finish this. Please try again or call support. {HELPLINES}")
            return {"status": "failed", "pending_action": None, "answer": answer, "intent": "system_error",
                    "citations": [], "grounded": True, "abstained": True, "handoff_ticket": None, "degraded": True,
                    "tools": [], "evidence": [], "verifier_problems": [], "follow_up": None}
        try:  # a crash mid-graph leaves the checkpoint at the failed node; the next turn starts fresh
            await self.graph.aupdate_state(config, {"route": "end"}, as_node="finalize")
        except Exception as state_error:  # noqa: BLE001 - the person already has a ticket and an answer
            log.error("the failed turn could not be closed: %s", type(state_error).__name__)
        metrics.ESCALATIONS.labels("system_error").inc()
        return {"status": "escalated", "pending_action": None, "answer": DEGRADED_TEXT.format(ticket=ticket), "intent": "system_error",
                "citations": [], "grounded": True, "abstained": True, "handoff_ticket": ticket, "degraded": True,
                "tools": [], "evidence": [], "verifier_problems": [], "follow_up": None}

    async def run_turn(self, **kw: Any) -> dict[str, Any]:
        result: dict[str, Any] = {}
        async for ev in self.stream_turn(**kw):
            if ev["type"] == "final":
                result = ev["result"]
        return result

    async def thread(self, user_id: str, thread_id: str) -> dict[str, Any]:
        st = await self.graph.aget_state({"configurable": {"thread_id": self.thread_key(user_id, thread_id)}})
        v = st.values or {}
        return {"thread_id": thread_id, "messages": v.get("messages", []), "entities": v.get("entities", {}), "summary": v.get("summary")}
