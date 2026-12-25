"""Model router: tier -> model, retries with jittered backoff, circuit breaker, fallback model,
and one trace span per call with tokens + cost.

The trade-off it encodes: intent/verification run on the fast tier (≈200-400 ms, cheap) because
they are narrow classification jobs; only synthesis and tool planning pay for the smart tier.
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Any

from ..config import Settings
from ..obs import metrics
from ..obs.tracing import current_trace, span
from ..reliability.breaker import CircuitBreaker
from ..reliability.budget import Reservation, UserBudget, current_budget_context
from ..reliability.bulkhead import Bulkhead, RetryBudget
from ..reliability.deadline import bounded_timeout, current_deadline
from ..reliability.degradation import DegradationController
from ..safety.minimization import minimize_messages
from ..store.tenant import current_org
from .base import LLM, LLMError, LLMResponse, Tier, ToolSpec, cost_usd
from .offline_llm import OfflineLLM

# Call kinds that must be repeatable: routing, planning, and repairing invalid output.
DETERMINISTIC_TASKS = {"classify", "plan_tools"}


log = logging.getLogger("sahay.llm")
REFUSED_PAUSE_S = 60.0  # after a provider refuses a client's key, wait before the next try
# The AI connection of the client that this turn belongs to. Nothing else may choose a client's provider.
_client: ContextVar[ModelRouter | None] = ContextVar("sahay_client_router", default=None)


def use_client_router(router: ModelRouter | None) -> None:
    """For the rest of this task, every model call goes to this client's own connection."""
    _client.set(router)


class BudgetExceeded(Exception):
    """The user has reached the configured daily LLM allowance."""


IMAGE_CHARS = 6000  # about 1,500 tokens: a picture is not billed by the length of its base64


def _content_chars(content: Any) -> int:
    if not isinstance(content, list):
        return len(str(content))
    return sum(IMAGE_CHARS if b.get("type") == "image" else len(str(b)) for b in content)


class ModelRouter:
    def __init__(self, settings: Settings, provider: LLM | None = None, degradation: DegradationController | None = None,
                 budget: UserBudget | None = None, local_provider: LLM | None = None, *, client: str | None = None,
                 on_refused: Callable[[], Awaitable[None]] | None = None,
                 on_used: Callable[[int, int, float], Awaitable[None]] | None = None, calls: int = 64) -> None:
        self.s = settings
        self.client = client  # the client organisation this router belongs to; None = the platform's own
        self._on_refused = on_refused
        self._on_used = on_used
        self._refused_until = float("-inf")
        self._calls = calls
        self.degradation = degradation or DegradationController()
        self.quota: Any | None = None  # database call quota; the factory sets it when a cap is configured
        self.budget = budget or UserBudget(None, daily_tokens=settings.daily_user_token_budget,
                                           daily_cost_usd=settings.daily_user_cost_budget_usd)
        if provider is not None:
            self.provider = provider
        elif settings.llm_provider == "vllm":
            from .vllm_adapter import VLLMAdapter

            if not settings.local_llm_endpoint:
                raise RuntimeError("SAHAY_LOCAL_LLM_ENDPOINT is required when SAHAY_LLM_PROVIDER=vllm")
            self.provider = VLLMAdapter(settings.local_llm_endpoint, timeout_s=settings.llm_timeout_s)
        elif settings.llm_provider == "gemini" or (
            settings.llm_provider == "auto" and os.environ.get("GEMINI_API_KEY")
        ):
            from .gemini_llm import GeminiLLM

            self.provider = GeminiLLM(timeout_s=settings.llm_timeout_s)
        elif settings.llm_provider == "anthropic" or (
            settings.llm_provider == "auto" and os.environ.get("ANTHROPIC_API_KEY")
        ):
            from .anthropic_llm import AnthropicLLM

            self.provider = AnthropicLLM(timeout_s=settings.llm_timeout_s)
        else:
            self.provider = OfflineLLM()
        if local_provider is not None:
            self.local_provider = local_provider
        elif settings.local_llm_enabled and settings.local_llm_endpoint and self.provider.name != "vllm":
            from .vllm_adapter import VLLMAdapter

            self.local_provider = VLLMAdapter(settings.local_llm_endpoint, timeout_s=settings.llm_timeout_s)
        else:
            self.local_provider = None  # type: ignore[assignment]
        self.breakers: dict[str, CircuitBreaker] = {}
        self._offline = OfflineLLM()
        self.retry_budget = RetryBudget(window=100, retry_fraction=0.1, min_retries=3)
        self._bulkheads: dict[str, Bulkhead] = {}
        self._no_connection: ModelRouter | None = None

    @property
    def active(self) -> ModelRouter:
        """The router for the current turn. A client without a connection gets the offline engine, never our key."""
        if self.client is not None:
            return self
        org = current_org()
        router = _client.get()
        if router is not None and router.client == org:
            return router
        if org is None:
            return self
        if self._no_connection is None:
            self._no_connection = ModelRouter(self.s.model_copy(update={"local_llm_enabled": False}), provider=self._offline,
                                              budget=self.budget, client="")
        return self._no_connection

    @property
    def mode(self) -> str:
        return self.active.provider.name

    def _reason(self, exc: Exception | None) -> str:
        """What may be stored about a failure. Text from a client's provider stays out of our traces and tickets."""
        if self.client is not None:
            return getattr(exc, "kind", type(exc).__name__)
        return str(exc) or type(exc).__name__

    async def _refused(self) -> None:
        self._refused_until = time.monotonic() + REFUSED_PAUSE_S
        if self._on_refused is None:
            return
        try:
            await self._on_refused()
        except Exception as exc:  # noqa: BLE001 - the turn still gets its safe answer
            log.error("connection status could not be saved: %s", type(exc).__name__)

    def _breaker(self, model: str) -> CircuitBreaker:
        if model not in self.breakers:
            self.breakers[model] = CircuitBreaker(model, self.s.breaker_failures, self.s.breaker_reset_s)
        return self.breakers[model]

    def _model_for(self, tier: Tier) -> str:
        if self.provider.name == "gemini":
            return self.s.gemini_model_fast if tier == "fast" else self.s.gemini_model_smart
        if self.provider.name == "vllm":
            return self.s.local_llm_model
        return self.s.model_fast if tier == "fast" else self.s.model_smart

    def _fallback_model(self) -> str:
        if self.provider.name == "vllm":
            return self.s.local_llm_model
        return self.s.gemini_model_fallback if self.provider.name == "gemini" else self.s.model_fallback

    def temperature_for(self, task: str, *, repair: bool = False) -> float:
        if repair or task in DETERMINISTIC_TASKS:
            return self.s.llm_temperature_deterministic
        return self.s.llm_temperature_answer

    async def generate(
        self,
        *,
        tier: Tier,
        system: str,
        messages: list[dict[str, Any]],
        task: str,
        tools: list[ToolSpec] | None = None,
        tool_choice: dict[str, Any] | None = None,
        max_tokens: int = 1024,
        hints: dict[str, Any] | None = None,
        model_override: str | None = None,
        repair: bool = False,
    ) -> LLMResponse:
        if (active := self.active) is not self:
            return await active.generate(tier=tier, system=system, messages=messages, task=task, tools=tools, tool_choice=tool_choice,
                                         max_tokens=max_tokens, hints=hints, repair=repair)
        temperature = self.temperature_for(task, repair=repair)
        primary = model_override or self._model_for(tier)
        fallback = self._fallback_model()
        if await self.degradation.get_level() >= 4:
            with span(f"llm.{task}", kind="llm", model="offline", tier=tier, degraded=True, degradation_level=4):
                if trace := current_trace():
                    trace.meta["degraded"] = True
                return await self._offline.generate(model="offline", system=system, messages=messages, tools=tools,
                                                   tool_choice=tool_choice, max_tokens=max_tokens, task=task, hints=hints,
                                                   temperature=temperature)
        if self.quota and self.provider.name != "offline" and not await self.quota.take(current_budget_context()[0]):
            with span(f"llm.{task}", kind="llm", model="offline", tier=tier, degraded=True, quota_exhausted=True):
                if trace := current_trace():
                    trace.meta["degraded"] = True
                return await self._offline.generate(model="offline", system=system, messages=messages, tools=tools,
                                                   tool_choice=tool_choice, max_tokens=max_tokens, task=task, hints=hints,
                                                   temperature=temperature)
        chain = [(primary, self.provider)] if primary == fallback else [(primary, self.provider), (fallback, self.provider)]
        if self.local_provider:
            chain.insert(0, (self.s.local_llm_model, self.local_provider))
        budget_user, emergency = current_budget_context()
        reservation: Reservation | None = None
        input_estimate = max(1, (len(system) + sum(_content_chars(m.get("content", "")) for m in messages)) // 4)
        estimate_tokens = input_estimate + max_tokens
        estimate_cost = cost_usd(primary, input_estimate, max_tokens)
        if budget_user and self.provider.name != "offline":
            multiplier = (self.s.llm_max_retries + 1) * len(chain)
            reservation = await self.budget.reserve(
                budget_user, estimate_tokens * multiplier, estimate_cost * multiplier, emergency=emergency
            )
            if reservation is None:
                raise BudgetExceeded("daily per-user LLM budget exceeded")
        self.retry_budget.record_request()
        last_err: Exception | None = None
        refused = self.client is not None and time.monotonic() < self._refused_until
        if refused:
            last_err = LLMError(kind="auth")
        for model, lane_provider in [] if refused else chain:
            breaker_key = model if lane_provider is self.provider else f"{lane_provider.name}:{model}"
            br = self._breaker(breaker_key)
            if not br.allow():
                metrics.LLM_ERRORS.labels(model, "breaker_open").inc()
                continue
            owns_probe = br.state == "half_open"
            try:
                started_at = time.monotonic()
                model_error: Exception | None = None
                for attempt in range(self.s.llm_max_retries + 1):
                    timeout = bounded_timeout(
                        configured=self.s.llm_timeout_s,
                        deadline=current_deadline(),
                        now=asyncio.get_running_loop().time(),
                        minimum=1.0,
                    )
                    if timeout is None:
                        last_err = TimeoutError("insufficient turn deadline for another model attempt")
                        model_error = last_err
                        break
                    applied = getattr(lane_provider, "applies_temperature", True)
                    with span(f"llm.{task}", kind="llm", model=model, tier=tier, attempt=attempt,
                              temperature=temperature if applied else None) as sp:
                        try:
                            resp = await asyncio.wait_for(
                                self._generate_bounded(model, system, messages, tools, tool_choice, max_tokens, task, hints,
                                                       provider=lane_provider, temperature=temperature),
                                timeout=timeout,
                            )
                        except Exception as e:
                            if getattr(e, "kind", None) == "auth":
                                # A wrong key is not an outage and a second try cannot help: no breaker, no retry, no other model.
                                metrics.LLM_ERRORS.labels(model, "auth").inc()
                                sp.status = "error"
                                sp.set(error=self._reason(e))
                                last_err, refused = e, True
                                await self._refused()
                                break
                            await self.degradation.observe(error_rate=1.0, p95_s=time.monotonic() - started_at,
                                                           all_breakers_open=bool(self.breakers) and all(b.state == "open" for b in self.breakers.values()))
                            metrics.LLM_ERRORS.labels(model, type(e).__name__).inc()
                            sp.status = "error"
                            sp.set(error=self._reason(e))
                            last_err = e
                            model_error = e
                            if getattr(e, "kind", None) == "quota":
                                break  # the limit is per minute: a second try in this turn only uses more of it
                            if attempt < self.s.llm_max_retries:
                                delay = min(2.0, 0.2 * 2**attempt) * (0.5 + random.random())
                                next_attempt = bounded_timeout(
                                    configured=self.s.llm_timeout_s,
                                    deadline=current_deadline(),
                                    now=asyncio.get_running_loop().time() + delay,
                                    minimum=1.0,
                                )
                                if next_attempt is None:
                                    break
                                if not self.retry_budget.allow_retry():
                                    break
                                self.retry_budget.record_retry()
                                await asyncio.sleep(delay)
                            continue
                        if owns_probe or br.state == "closed":
                            br.record_success(time.monotonic() - started_at)
                        await self.degradation.observe(error_rate=0.0, p95_s=time.monotonic() - started_at,
                                                       all_breakers_open=False)
                        real_model = resp.model or model
                        c = cost_usd(real_model, resp.tokens_in - resp.cached_tokens, resp.tokens_out) + cost_usd(
                            real_model, int(resp.cached_tokens * 0.1), 0
                        )
                        sp.set(
                            tokens_in=resp.tokens_in, tokens_out=resp.tokens_out, cached_tokens=resp.cached_tokens,
                            cost_usd=c, stop_reason=resp.stop_reason, fallback=model != primary,
                            tool_calls=[{"name": t.name, "args": t.args} for t in resp.tool_calls],
                        )
                        metrics.LLM_TOKENS.labels(real_model, "in").inc(resp.tokens_in)
                        metrics.LLM_TOKENS.labels(real_model, "out").inc(resp.tokens_out)
                        if reservation and budget_user:
                            await self.budget.commit(budget_user, reservation, resp.tokens_in + resp.tokens_out, c)
                            reservation = None
                        if self._on_used:
                            await self._on_used(resp.tokens_in, resp.tokens_out, c)
                        return resp
                if model_error is not None and (owns_probe or br.state == "closed"):
                    br.record_failure(time.monotonic() - started_at)
            finally:
                if owns_probe:
                    br.release_probe()
            if refused:
                break
        if self.s.degrade_to_offline and self.provider.name != "offline":
            if reservation and budget_user:
                await self.budget.commit(budget_user, reservation, 0, 0)
                reservation = None
            # Every model is down or its breaker is open. A grounded, extractive answer from
            # the offline engine beats an error page; the trace and the UI mark the turn.
            with span(f"llm.{task}", kind="llm", model="offline", tier=tier, degraded=True, cause=self._reason(last_err)[:200]):
                resp = await self._offline.generate(model="offline", system=system, messages=messages, tools=tools,
                                                    tool_choice=tool_choice, max_tokens=max_tokens, task=task, hints=hints,
                                                    temperature=temperature)
            metrics.LLM_ERRORS.labels(primary, "degraded_offline").inc()
            if (tr := current_trace()) is not None:
                tr.meta["degraded"] = True
                if refused and self.client:
                    tr.meta["connection"] = "refused"
            return resp
        if reservation and budget_user:
            await self.budget.commit(budget_user, reservation, 0, 0)
        raise LLMError(f"all models failed for task={task}: {self._reason(last_err)}")

    async def _generate_bounded(self, model, system, messages, tools, tool_choice, max_tokens, task, hints, *,
                                provider=None, temperature=None):
        bulkhead = self._bulkheads.setdefault(model, Bulkhead(self._calls))
        outbound_messages = minimize_messages(messages, enabled=self.s.phi_minimization_enabled)
        outbound_system = minimize_messages([{"content": system}], enabled=self.s.phi_minimization_enabled)[0]["content"]
        async with bulkhead:
            return await (provider or self.provider).generate(
                model=model, system=outbound_system, messages=outbound_messages, tools=tools,
                tool_choice=tool_choice, max_tokens=max_tokens, task=task, hints=hints, temperature=temperature,
            )
