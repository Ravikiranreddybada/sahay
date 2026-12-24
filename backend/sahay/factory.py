"""Builds the dependency graph once (API lifespan, eval runner, tests)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse

from .agent.graph import Deps, load_prompts
from .agent.runner import Agent
from .channels.otp import build_otp_sender
from .channels.outbox import Outbox, PostgresOutbox
from .channels.ownership import WhatsAppOwnership
from .channels.reminders import ReminderService
from .channels.whatsapp import WhatsAppChannel
from .config import Settings, get_settings
from .flags import FeatureFlags
from .health.intake import DocumentIntake
from .llm.base import LLM
from .llm.router import ModelRouter
from .mcp_servers import servers
from .mcp_servers.hub import MCPHub
from .mcp_servers.store import DomainStore, PostgresDomainStore
from .obs.export import LocalEventExporter
from .obs.tracing import AsyncPostgresTraceStore, TraceStore
from .rag.index import HybridIndex
from .reliability.admission import AdmissionController
from .reliability.budget import UserBudget
from .reliability.cache import SemanticCache, cache_threshold
from .reliability.degradation import DegradationController
from .safety.consent import DisclaimerGate
from .store.consent_grants import ConsentGrants
from .store.demo_accounts import DemoAccounts
from .store.handoff import AsyncPostgresHandoffQueue, HandoffQueue
from .store.sql import PostgresSql, SqliteSql
from .store.usage import CallQuota
from .tenancy.knowledge import build_indexes

log = logging.getLogger(__name__)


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

    return aioredis.from_url(str(settings.redis_url), **redis_client_options(settings))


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
        if s.database_url:
            domain: Any = PostgresDomainStore(s.database_url)
            domain.bind(pool, asyncio.get_running_loop())
            sql: Any = PostgresSql(pool)
        else:
            domain = DomainStore(d / "domain.sqlite", reseed_stale=s.env == "dev" and not s.platform_live)
            sql = SqliteSql({"domain": d / "domain.sqlite", "traces": d / "traces.sqlite",
                             "handoffs": d / "handoffs.sqlite", "channels": d / "channels.sqlite",
                             "checkpoints": s.checkpoint_db})
        servers.set_store(domain)
        from .rag.rerank import TEIReranker
        from .rag.tei_client import TEIEmbedder

        reranker = TEIReranker(s.reranker_endpoint, timeout_s=s.reranker_timeout_s) if s.reranker_endpoint else None
        index: Any = HybridIndex(
            TEIEmbedder(s.tei_endpoint, model=s.tei_model, timeout_s=s.tei_timeout_s, hashing_fallback=False)
            if s.tei_endpoint else None,
            reranker=reranker,
        )
        index.load_dir(s.kb_dir)
        if s.tei_endpoint and not index.vectors.any(axis=1).all():
            log.warning("embedding server unavailable at startup; the index uses the hashing embedder")
            index = HybridIndex(reranker=reranker)
            index.load_dir(s.kb_dir)
        # Postgres holds one transactional version shared by every replica.  Keep
        # the local snapshot if the database is temporarily unavailable at startup.
        if s.shared_index_enabled and s.database_url and pool is not None:
            from .rag.pg_index import PostgresHybridIndex
            pg_index = PostgresHybridIndex(pool, index.embedder)
            try:
                await pg_index.replace(index.chunks)
                index = pg_index
            except Exception as exc:
                log.warning("shared retrieval index unavailable at startup: %s", type(exc).__name__)
        threshold = cache_threshold(s.semantic_cache_threshold, index.embedder.id)
        if redis is not None:
            from .reliability.redis_backends import RedisSemanticCache

            cache: Any = RedisSemanticCache(redis, index.embedder, threshold, s.semantic_cache_ttl_s)
        else:
            cache = SemanticCache(index.embedder, threshold, s.semantic_cache_ttl_s)
        hub = MCPHub()
        await hub.start()
        stack.push_async_callback(hub.stop)
        traces: Any = AsyncPostgresTraceStore(pool) if s.database_url else TraceStore(str(d / "traces.sqlite"))
        handoffs: Any = AsyncPostgresHandoffQueue(pool) if s.database_url else HandoffQueue(str(d / "handoffs.sqlite"))
        deps = Deps(
            settings=s, router=ModelRouter(s, provider=provider, degradation=DegradationController(redis),
                                           budget=UserBudget(redis, daily_tokens=s.daily_user_token_budget,
                                                             daily_cost_usd=s.daily_user_cost_budget_usd)),
            hub=hub, index=index, cache=cache,
            traces=traces,
            handoffs=handoffs,
            prompts=load_prompts(),
            sql=sql,
            org_indexes=build_indexes(s.kb_dir, index.embedder, reranker),
        )
        if s.platform_live:
            from .connections.ai import ClientRouters
            from .connections.vault import Vault
            from .tenancy.documents import ClientDocuments

            deps.documents = ClientDocuments(sql, index.embedder, reranker)
            deps.clients = ClientRouters(s, sql, Vault.from_settings(s), deps.router.budget, redis)
            stack.push_async_callback(deps.clients.http.close)
        if s.llm_daily_call_limit or s.llm_daily_call_limit_per_user:
            deps.router.quota = CallQuota(sql, total=s.llm_daily_call_limit, per_user=s.llm_daily_call_limit_per_user)
        if s.otlp_endpoint:
            from .obs.otel import OTLPExporter

            hdrs = dict(kv.split("=", 1) for kv in (s.otlp_headers or "").split(",") if "=" in kv)
            prov = "sahay.offline" if deps.router.mode == "offline" else deps.router.mode
            deps.traces.exporter = OTLPExporter(s.otlp_endpoint, hdrs, provider=prov)
        agent = Agent(deps, checkpointer)
        agent.redis = redis
        agent.db_pool = pool
        agent.flags = FeatureFlags(redis)
        agent.consent_gate = DisclaimerGate(sql, agent.flags, s.disclaimer_text)
        agent.consent_grants = ConsentGrants(sql, build_otp_sender(s, d), secret=s.auth_secret,
                                             ttl_s=s.consent_otp_ttl_s, max_attempts=s.consent_otp_max_attempts)
        agent.whatsapp_ownership = WhatsAppOwnership(sql, secret=s.auth_secret, link_ttl_s=s.whatsapp_link_code_ttl_s,
                                                     nonce_ttl_s=s.whatsapp_nonce_ttl_s)
        agent.demo_accounts = DemoAccounts(sql)
        agent.document_intake = DocumentIntake(d / "documents", s.auth_secret, s.document_max_bytes, s.ocr_endpoint)
        agent.event_exporter = LocalEventExporter(s.event_export_path or d / "events.ndjson", s.auth_secret,
                                                  enabled=s.event_export_enabled)
        if redis is not None:
            from .reliability.redis_backends import RedisAdmissionController

            agent.admission = RedisAdmissionController(redis, s.max_inflight_turns)
        else:
            agent.admission = AdmissionController(s.max_inflight_turns)
        if s.platform_live:
            from .tenancy.gate import ClientGate

            agent.client_gate = ClientGate(s, sql, redis)
        yield agent


@dataclass
class Channels:
    outbox: Any
    whatsapp: WhatsAppChannel
    reminders: ReminderService


def build_channels(agent: Agent, settings: Settings, data_dir: Path) -> Channels:
    if settings.database_url:
        outbox: Any = PostgresOutbox(agent.db_pool, max_attempts=settings.outbox_max_attempts)
    else:
        outbox = Outbox(str(data_dir / "channels.sqlite"), max_attempts=settings.outbox_max_attempts)
        cast(Any, agent.deps.sql).paths["channels"] = data_dir / "channels.sqlite"
    wa = WhatsAppChannel(settings, agent, outbox, ownership=agent.whatsapp_ownership)
    return Channels(outbox=outbox, whatsapp=wa, reminders=ReminderService(servers.store(), outbox, wa))
