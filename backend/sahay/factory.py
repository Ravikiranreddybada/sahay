"""Builds the dependency graph once (API lifespan, eval runner, tests)."""

from __future__ import annotations

from contextlib import AsyncExitStack, asynccontextmanager
from urllib.parse import urlparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator

from .agent.graph import Agent, Deps, load_prompts
from .channels.outbox import Outbox, PostgresOutbox
from .channels.reminders import ReminderService
from .channels.whatsapp import WhatsAppChannel
from .config import Settings, get_settings
from .llm.base import LLM
from .llm.router import ModelRouter
from .mcp_servers import servers
from .mcp_servers.hub import MCPHub
from .mcp_servers.store import DomainStore, PostgresDomainStore
from .obs.tracing import AsyncPostgresTraceStore, TraceStore
from .rag.index import HybridIndex
from .reliability.cache import SemanticCache
from .reliability.admission import AdmissionController
from .reliability.degradation import DegradationController
from .reliability.budget import UserBudget
from .store.handoff import HandoffQueue, AsyncPostgresHandoffQueue


def redis_security_valid(settings: Settings) -> bool:
    if not settings.redis_url:
        return False
    return urlparse(settings.redis_url).scheme == "rediss" or bool(settings.redis_auth_token)


def redis_client_options(settings: Settings) -> dict[str, Any]:
    options: dict[str, Any] = {
        "max_connections": settings.redis_max_connections,
        "health_check_interval": settings.redis_health_check_interval_s,
        "retry_on_timeout": True,
        "socket_timeout": settings.redis_socket_timeout_s,
        "socket_connect_timeout": settings.redis_socket_connect_timeout_s,
    }
    if settings.redis_auth_token:
        options["password"] = settings.redis_auth_token
    return options


def create_redis_client(settings: Settings) -> Any:
    import redis.asyncio as aioredis

    return aioredis.from_url(settings.redis_url, **redis_client_options(settings))


@asynccontextmanager
async def build_agent(settings: Settings | None = None, *, provider: LLM | None = None, data_dir: Path | None = None,
                      checkpointer: Any | None = None, redis: Any | None = None, pool: Any | None = None) -> AsyncIterator[Agent]:
    s = settings or get_settings()
    async with AsyncExitStack() as stack:
        owns_pool = bool(s.database_url and pool is None)
        if owns_pool:
            from .store.pool import create_pool

            pool = create_pool(s)
            await pool.open()
            stack.push_async_callback(pool.close)
        d = data_dir or s.data_dir
        d.mkdir(parents=True, exist_ok=True)
        servers.set_store(PostgresDomainStore(s.database_url) if s.database_url else DomainStore(d / "domain.sqlite", reseed_stale=s.env == "dev"))
        from .rag.tei_client import TEIEmbedder
        from .rag.rerank import TEIReranker

        index = HybridIndex(
            TEIEmbedder(s.tei_endpoint, model=s.tei_model) if s.tei_endpoint else None,
            reranker=TEIReranker(s.reranker_endpoint) if s.reranker_endpoint else None,
        )
        index.load_dir(s.kb_dir)
        if redis is not None:
            from .reliability.redis_backends import RedisSemanticCache

            cache: Any = RedisSemanticCache(redis, index.embedder, s.semantic_cache_threshold, s.semantic_cache_ttl_s)
        else:
            cache = SemanticCache(index.embedder, s.semantic_cache_threshold, s.semantic_cache_ttl_s)
        hub = MCPHub()
        await hub.start()
        stack.push_async_callback(hub.stop)
        deps = Deps(
            settings=s, router=ModelRouter(s, provider=provider, degradation=DegradationController(redis),
                                           budget=UserBudget(redis, daily_tokens=s.daily_user_token_budget,
                                                             daily_cost_usd=s.daily_user_cost_budget_usd)),
            hub=hub, index=index, cache=cache,
            traces=AsyncPostgresTraceStore(pool) if s.database_url else TraceStore(str(d / "traces.sqlite")),
            handoffs=AsyncPostgresHandoffQueue(pool) if s.database_url else HandoffQueue(str(d / "handoffs.sqlite")),
            prompts=load_prompts(),
        )
        if s.otlp_endpoint:
            from .obs.otel import OTLPExporter

            hdrs = dict(kv.split("=", 1) for kv in (s.otlp_headers or "").split(",") if "=" in kv)
            prov = "sahay.offline" if deps.router.mode == "offline" else deps.router.mode
            deps.traces.exporter = OTLPExporter(s.otlp_endpoint, hdrs, provider=prov)
        agent = Agent(deps, checkpointer)
        agent.redis = redis
        agent.db_pool = pool
        if redis is not None:
            from .reliability.redis_backends import RedisAdmissionController

            agent.admission = RedisAdmissionController(redis, s.max_inflight_turns)
        else:
            agent.admission = AdmissionController(s.max_inflight_turns)
        yield agent


@dataclass
class Channels:
    outbox: Any
    whatsapp: WhatsAppChannel
    reminders: ReminderService


def build_channels(agent: Agent, settings: Settings, data_dir: Path) -> Channels:
    outbox: Any = PostgresOutbox(settings.database_url) if settings.database_url else Outbox(str(data_dir / "channels.sqlite"))
    wa = WhatsAppChannel(settings, agent, outbox)
    return Channels(outbox=outbox, whatsapp=wa, reminders=ReminderService(servers.store(), outbox, wa))
