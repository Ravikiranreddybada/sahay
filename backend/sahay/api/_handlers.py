"""FastAPI entrypoint. `uvicorn sahay.main:app --port 8000`"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import date
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from .. import auth
from ..agent.graph import Agent
from ..auth import Principal
from ..channels import whatsapp as wa
from ..config import Settings, get_settings
from ..errors import install_error_handlers
from ..factory import build_agent, build_channels, create_redis_client, redis_security_valid
from ..health.extract import (
    ExtractionUnavailable,
    LabValue,
    Medicine,
    can_read_photos,
    extract,
)
from ..mcp_servers import servers
from ..obs.cost import conversation_cost
from ..obs.logging import configure_logging, request_context, set_context, user_hash
from ..obs.otel import to_otlp
from ..obs.sse import SSEReplayBuffer
from ..obs.tracing import trace_call
from ..reliability.budget import set_budget_context
from ..reliability.ratelimit import TokenBucket
from ..safety.injection import rules_catalog
from ..safety.pii import redact
from ..store import family, sandbox, uploads
from ..store.checkpoint import setup_checkpointer
from ..store.demo_accounts import Account, DemoAccounts, EmailTaken
from ..store.erasure import Context as ErasureContext
from ..store.erasure import erase_user, export_user, retry_pending
from ..store.retention import run_if_enabled
from ..store.sandbox import sweep_sandboxes
from ..store.sql import store_call
from .client_ip import client_ip, proxy_networks, public_rate_limit, webhook_rate_limit

log = logging.getLogger("sahay.api")
configure_logging()
DEMO_PERSONAS = {"U1001", "U1002", "U1003"}


class ChatIn(BaseModel):
    thread_id: str | None = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")
    message: str = Field(min_length=1, max_length=2000)


class ConfirmIn(BaseModel):
    thread_id: str = Field(max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")
    approved: bool


class FeedbackIn(BaseModel):
    trace_id: str = Field(max_length=64)
    rating: int = Field(ge=-1, le=1)
    comment: str | None = Field(None, max_length=1000)


class LoginIn(BaseModel):
    persona: str = Field(description="U1001 | U1002 | U1003 | ops")
    visitor: str | None = Field(None, max_length=64, description="signed demo visitor token from an earlier login")


class ResolveIn(BaseModel):
    note: str | None = Field(None, max_length=500)


class FamilyIn(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"^[^\d<>{}\[\]]+$")
    relation: Literal["father", "mother", "child"]
    born: date


class ReplyIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    close: bool = False


class SimulateIn(BaseModel):
    phone: str = Field(pattern=r"^\d{10,15}$")
    text: str = Field(min_length=1, max_length=2000)


class SynthesizeIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: str = Field(default="en", max_length=20)
    format: str = Field(default="wav", pattern="^(wav|mp3|ogg)$")


class DocumentConfirmIn(BaseModel):
    document_id: str = Field(min_length=12, max_length=64, pattern=r"^[a-f0-9]+$")
    # the rows as the person left them after checking; absent, only the document text is kept
    medicines: list[Medicine] | None = Field(None, max_length=30)
    results: list[LabValue] | None = Field(None, max_length=40)


def check_settings(s: Settings) -> None:
    if s.env == "demo":
        if not s.dev_login:
            raise RuntimeError("demo requires the public demo login (SAHAY_DEV_LOGIN=true)")
        if not s.database_url:
            log.warning("demo is running on SQLite: accounts, records and logouts are lost when the disk is reset")
        if s.auth_secret == Settings.model_fields["auth_secret"].default or len(s.auth_secret) < 32:
            raise RuntimeError("SAHAY_AUTH_SECRET must be set to a strong secret in demo")
        if s.ops_key and len(s.ops_key) < 24:
            raise RuntimeError("SAHAY_OPS_KEY must be at least 24 characters in demo")
        if s.otp_provider == "fake":
            raise RuntimeError("fake OTP is not permitted in demo")
        return
    if s.env != "dev":
        if s.auth_secret == Settings.model_fields["auth_secret"].default or len(s.auth_secret) < 32:
            raise RuntimeError("SAHAY_AUTH_SECRET must be set to a strong secret outside dev")
        if s.dev_login:
            raise RuntimeError("SAHAY_DEV_LOGIN must be false outside dev")
        if not s.oidc_issuer or not s.oidc_audience:
            raise RuntimeError("SAHAY_OIDC_ISSUER and SAHAY_OIDC_AUDIENCE are required outside dev")
        if s.ops_key:
            raise RuntimeError("SAHAY_OPS_KEY is not permitted outside dev; use OIDC ops roles")
        if not s.database_url or not s.redis_url:
            raise RuntimeError("SAHAY_DATABASE_URL and SAHAY_REDIS_URL are required outside dev")
        if not redis_security_valid(s):
            raise RuntimeError("SAHAY_REDIS_URL must use rediss:// or SAHAY_REDIS_AUTH_TOKEN must be set outside dev")
        if not s.cors_origins:
            raise RuntimeError("SAHAY_CORS_ORIGINS must list the production web origins")
        if s.llm_provider == "auto":
            raise RuntimeError("SAHAY_LLM_PROVIDER must be explicit outside dev")
        if not s.whatsapp_verify_token or s.whatsapp_verify_token == "sahay-dev-verify":
            raise RuntimeError("SAHAY_WHATSAPP_VERIFY_TOKEN must be set outside dev")
        if not s.outbox_encryption_key:
            raise RuntimeError("SAHAY_OUTBOX_ENCRYPTION_KEY is required outside dev")
        if s.otp_provider == "fake":
            raise RuntimeError("SAHAY_OTP_PROVIDER=fake is only permitted in dev")
        if not s.whatsapp_link_required:
            raise RuntimeError("SAHAY_WHATSAPP_LINK_REQUIRED must stay true outside dev")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    s = get_settings()
    check_settings(s)
    app.state.settings = s
    app.state.draining = False
    proxy_networks(s.trusted_proxy_cidrs)  # a malformed range stops startup
    async with AsyncExitStack() as stack:
        # Durable conversation state: Postgres in prod (any replica can resume any thread,
        # including a paused confirmation), SQLite on a laptop.
        if s.database_url:
            from ..store.pool import create_pool

            app.state.db_pool = create_pool(s)
            await app.state.db_pool.open()
            stack.push_async_callback(app.state.db_pool.close)
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

            cp: Any = await stack.enter_async_context(AsyncPostgresSaver.from_conn_string(s.database_url))
            await setup_checkpointer(s.database_url, cp)
        else:
            from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

            cp = await stack.enter_async_context(AsyncSqliteSaver.from_conn_string(str(s.checkpoint_db)))
        redis = None
        if s.redis_url:
            redis = create_redis_client(s)
            app.state.redis = redis
            stack.push_async_callback(redis.aclose)
        agent = await stack.enter_async_context(build_agent(s, checkpointer=cp, redis=redis, pool=getattr(app.state, "db_pool", None)))
        app.state.agent = agent
        app.state.channels = build_channels(agent, s, s.data_dir)
        if s.env not in {"dev", "demo"}:
            from ..channels.inbound_jobs import AsyncInboundJobs

            app.state.inbound_jobs = AsyncInboundJobs(app.state.db_pool)
            await app.state.inbound_jobs.check_schema()
        if redis is not None:
            from ..reliability.redis_backends import RedisTokenBucket

            app.state.limiter = RedisTokenBucket(redis, s.rate_limit_per_min, expected_replicas=s.expected_replicas)
            app.state.ip_limiter = RedisTokenBucket(redis, s.ip_rate_limit_per_min, prefix="sahay:rl:ip:",
                                                    expected_replicas=s.expected_replicas)
            app.state.webhook_limiter = RedisTokenBucket(redis, s.webhook_ip_rate_limit_per_min, prefix="sahay:rl:wh:",
                                                         expected_replicas=s.expected_replicas)
        else:
            app.state.limiter = TokenBucket(s.rate_limit_per_min)
            app.state.ip_limiter = TokenBucket(s.ip_rate_limit_per_min)
            app.state.webhook_limiter = TokenBucket(s.webhook_ip_rate_limit_per_min)
        app.state.mcp = app.state.mcp_app = None
        if s.mcp_public_url:
            from .. import mcp_gateway

            async def allow(user_id: str) -> bool:
                return (await app.state.limiter.acquire(f"mcp:{user_id}"))[0]

            assert agent.deps.sql is not None  # build_agent always sets one
            gateway, app.state.mcp, app.state.mcp_app = mcp_gateway.build(
                hub=lambda: agent.deps.hub, allow=allow, sql=agent.deps.sql, base_url=s.mcp_public_url, web_url=s.web_public_url)
            await stack.enter_async_context(gateway.session_manager.run())
        sweeper = asyncio.create_task(_reminder_loop(app, s.reminder_interval_s)) if s.env == "dev" and s.reminder_interval_s > 0 else None
        # Outside dev the worker process owns retention and erasure retries.
        maintenance = asyncio.create_task(_maintenance_loop(app)) if s.env in {"dev", "demo"} else None
        try:
            yield
        finally:
            app.state.draining = True
            await _wait_for_drain(app.state.agent, s.shutdown_drain_s)
            close_traces = getattr(app.state.agent.deps.traces, "close", None)
            if close_traces:
                await close_traces()
            if sweeper:
                sweeper.cancel()
            if maintenance:
                maintenance.cancel()


async def _wait_for_drain(agent: Any, timeout_s: float) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout_s
    while getattr(agent, "active_turns", 0) > 0:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            return False
        await asyncio.sleep(min(0.05, remaining))
    return True


def _ensure_accepting(req: Request) -> None:
    if getattr(req.app.state, "draining", False):
        raise HTTPException(503, "Service is shutting down. Please retry shortly.", headers={"Retry-After": "5"})


async def _reminder_loop(app: FastAPI, every_s: int) -> None:
    while True:
        await asyncio.sleep(every_s)
        try:
            await app.state.channels.reminders.sweep()
        except Exception:  # noqa: BLE001 - a failed sweep retries next interval; the log key makes it safe
            log.exception("reminder sweep failed")


async def _maintenance_loop(app: FastAPI, every_s: int = 60) -> None:
    loop = asyncio.get_running_loop()
    next_retention = 0.0
    while True:
        await asyncio.sleep(every_s)
        agent = app.state.agent
        try:
            await retry_pending(agent)
            await sweep_sandboxes(agent)
            await agent.deps.sql.execute("domain", "DELETE FROM revoked_sessions WHERE expires_at < ?", (time.time(),))
            if loop.time() >= next_retention:
                await run_if_enabled(agent.deps.sql, app.state.settings, agent.flags)
                next_retention = loop.time() + app.state.settings.retention_interval_s
        except Exception as exc:  # noqa: BLE001 - tried again on the next pass
            log.error("maintenance failed: %s", type(exc).__name__)


class RequestSizeLimitMiddleware:
    """Pure ASGI byte counter that rejects before buffering an untrusted request body."""

    def __init__(self, app, *, limit: int | None = None) -> None:
        self.app = app
        self.limit = limit

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        try:
            length = int(headers.get(b"content-length", b"0"))
        except ValueError:
            await self._reject(send, 400, "Invalid Content-Length.")
            return
        settings = getattr(scope.get("app").state, "settings", None)
        limit = self.limit or (settings.max_request_bytes if settings else Settings().max_request_bytes)
        if not self.limit and scope.get("path") in ("/v1/health/documents/draft", "/v1/media/transcriptions"):
            limit = max(limit, (settings or Settings()).upload_max_request_bytes)
        if length > limit:
            await self._reject(send, 413, "Request body too large.")
            return
        total = 0
        oversized = False

        async def counted_receive():
            nonlocal total, oversized
            if oversized:
                return {"type": "http.disconnect"}
            event = await receive()
            if event.get("type") == "http.request":
                total += len(event.get("body", b""))
                if total > limit:
                    oversized = True
                    return {"type": "http.disconnect"}
            return event

        async def guarded_send(message):
            if not oversized:
                await send(message)

        await self.app(scope, counted_receive, guarded_send)
        if oversized:
            await self._reject(send, 413, "Request body too large.")

    @staticmethod
    async def _reject(send, status: int, detail: str) -> None:
        body = json.dumps({"detail": detail}).encode()
        await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


app = FastAPI(title="Sahay API", version=package_version("sahay"), lifespan=lifespan)
install_error_handlers(app)
_sse_replay = SSEReplayBuffer()
def cors_origins_for(settings: Settings) -> list[str]:
    origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
    if settings.env == "dev":
        origins = ["http://localhost:3000", "http://127.0.0.1:3000", *origins]
    return list(dict.fromkeys(origins))


app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins_for(get_settings()),
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Ops-Key", "Last-Event-ID"],
    expose_headers=["X-Next-Cursor", "X-Reauth-Required"],
)
app.add_middleware(RequestSizeLimitMiddleware)


class McpGatewayPaths:
    """Hand the outside-client OAuth and MCP paths to the gateway, rate limited by address."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        from ..mcp_gateway import PATHS

        state = getattr(scope.get("app"), "state", None)
        mcp_app = getattr(state, "mcp_app", None)
        if scope["type"] != "http" or mcp_app is None or scope["path"] not in PATHS:
            await self.inner(scope, receive, send)
            return
        ok, retry = await scope["app"].state.ip_limiter.acquire(f"mcp:{client_ip(Request(scope))}")
        if not ok:
            await JSONResponse({"error": "slow_down"}, status_code=429, headers={"Retry-After": str(int(retry) + 1)})(scope, receive, send)
            return
        await mcp_app(scope, receive, send)


app.add_middleware(McpGatewayPaths)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an application instance with CORS derived from its settings."""
    built = FastAPI(title="Sahay API", version=package_version("sahay"), lifespan=lifespan)
    install_error_handlers(built)
    for route in app.routes:
        built.router.routes.append(route)
    for exception_type, handler in app.exception_handlers.items():
        built.exception_handlers[exception_type] = handler
    selected = settings or get_settings()
    built.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins_for(selected),
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Ops-Key", "Last-Event-ID"],
        expose_headers=["X-Next-Cursor", "X-Reauth-Required"],
    )
    built.add_middleware(RequestSizeLimitMiddleware)
    built.add_middleware(McpGatewayPaths)
    return built


@app.middleware("http")
async def request_log_context(req: Request, call_next: Any) -> Response:
    request_id = req.headers.get("x-request-id", "")
    if not request_id or len(request_id) > 128 or not request_id.isprintable():
        request_id = uuid.uuid4().hex
    traceparent = req.headers.get("traceparent", "")
    with request_context(request_id=request_id, trace_id=traceparent[3:35] if len(traceparent) == 55 else "", traceparent=traceparent):
        return await call_next(req)


def _agent(req: Request):
    return req.app.state.agent


async def _limit(req: Request, key: str) -> None:
    ok, retry = await req.app.state.limiter.acquire(key)
    if not ok:
        raise HTTPException(429, "Too many messages. Please wait a moment.", headers={"Retry-After": str(int(retry) + 1)})


def _sse(ev: dict[str, Any]) -> bytes:
    return f"event: {ev['type']}\ndata: {json.dumps(ev, default=str)}\n\n".encode()


# ------------------------------------------------------------------------------- auth
async def dev_login(body: LoginIn, req: Request) -> dict[str, Any]:
    """Public demo sign-in. Members are synthetic families; "ops" is read-only without the ops key."""
    s: Settings = req.app.state.settings
    if not s.dev_login:
        raise HTTPException(404, "Not found")
    await _limit(req, f"login:{client_ip(req)}")
    visitor, signed = sandbox.read_visitor(s.auth_secret, body.visitor)

    def session(sub: str, role: str) -> dict[str, Any]:
        return {"token": auth.issue(s.auth_secret, sub, role, s.token_ttl_s), "role": role, "sub": sub, "visitor": signed}

    if body.persona == "ops":
        supplied = req.headers.get("x-ops-key")
        if supplied is not None:
            if not s.ops_key or not hmac.compare_digest(s.ops_key.encode(), supplied.encode()):
                raise HTTPException(403, "That operations key is not right.")
            return session("ops-demo", "ops")
        if s.env == "dev" and not s.ops_key:
            return session("ops-demo", "ops")  # a laptop with no key configured
        return session(f"viewer-{visitor}", "viewer")
    if body.persona not in DEMO_PERSONAS:
        raise HTTPException(400, "Unknown demo persona")
    if not _sandboxed(s):
        return session(body.persona, "member")
    return session(await sandbox.ensure_sandbox(_agent(req).deps.sql, body.persona, visitor), "member")


def _sandboxed(s: Settings) -> bool:
    return s.env == "demo" if s.demo_sandbox is None else s.demo_sandbox


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)
    city: str = Field("", max_length=80)


class SigninIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=200)


def _demo_accounts(req: Request) -> DemoAccounts:
    return req.app.state.agent.demo_accounts


def _account_session(s: Settings, a: Account) -> dict[str, Any]:
    token = auth.issue(s.auth_secret, a.id, "member", s.token_ttl_s)
    return {"token": token, "role": "member", "sub": a.id, "name": a.name, "city": a.city, "email": a.email}


async def dev_signup(body: SignupIn, req: Request) -> dict[str, Any]:
    s: Settings = req.app.state.settings
    if not s.dev_login:
        raise HTTPException(404, "Not found")
    await _limit(req, f"login:{client_ip(req)}")
    try:
        account = await _demo_accounts(req).create(body.email, body.name, body.city, body.password)
    except EmailTaken as err:
        raise HTTPException(409, "An account with this email already exists. Log in instead.") from err
    return _account_session(s, account)


async def dev_signin(body: SigninIn, req: Request) -> dict[str, Any]:
    s: Settings = req.app.state.settings
    if not s.dev_login:
        raise HTTPException(404, "Not found")
    await _limit(req, f"login:{client_ip(req)}")
    account = await _demo_accounts(req).check(body.email, body.password)
    if account is None:
        raise HTTPException(401, "That email and password don't match an account.")
    return _account_session(s, account)


if Settings().env in {"dev", "demo"}:
    app.add_api_route("/v1/auth/dev-login", dev_login, methods=["POST"], dependencies=[Depends(public_rate_limit)])
    app.add_api_route("/v1/auth/dev-signup", dev_signup, methods=["POST"], dependencies=[Depends(public_rate_limit)])
    app.add_api_route("/v1/auth/dev-signin", dev_signin, methods=["POST"], dependencies=[Depends(public_rate_limit)])


@app.post("/v1/auth/logout")
async def logout(req: Request) -> dict[str, bool]:
    token = auth._bearer(req)
    if not token:
        raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})
    principal = auth.verify_principal(req.app.state.settings, token)
    redis = getattr(req.app.state, "redis", None)
    if principal.jti and principal.exp:
        await auth.revoke_jti(redis, principal.jti, principal.exp, req.app.state.agent.deps.sql)
    return {"ok": True}


@app.get("/v1/me")
async def me(p: Principal = Depends(auth.member)) -> dict[str, Any]:
    rows = await asyncio.to_thread(servers.store().q, "SELECT name, city, plan FROM users WHERE user_id=?", (p.sub,))
    return {"user_id": p.sub, **(rows[0] if rows else {})}


async def _account_profile(req: Request, p: Principal) -> tuple[str, str]:
    """(name, city) of an email demo account; onboarding is only for those."""
    rows = await _agent(req).deps.sql.fetch("domain", "SELECT name, city FROM demo_accounts WHERE id=?", (p.sub,))
    if not rows or not req.app.state.settings.dev_login:
        raise HTTPException(400, "Sample records and family can be added to an email account only.")
    return rows[0]["name"], rows[0]["city"]


@app.post("/v1/me/sample-records")
async def add_sample(req: Request, p: Principal = Depends(auth.member)) -> dict[str, bool]:
    name, city = await _account_profile(req, p)
    try:
        await family.add_sample_records(_agent(req).deps.sql, p.sub, name, city)
    except family.FamilyError as exc:
        raise HTTPException(exc.status, exc.message) from exc
    return {"added": True}


@app.post("/v1/me/family")
async def add_family(body: FamilyIn, req: Request, p: Principal = Depends(auth.member)) -> dict[str, str]:
    name, city = await _account_profile(req, p)
    try:
        return await family.add_family_member(_agent(req).deps.sql, p.sub, name, city, member=body.name.strip(),
                                              relation=body.relation, born=body.born)
    except family.FamilyError as exc:
        raise HTTPException(exc.status, exc.message) from exc


@app.delete("/v1/me/account")
async def delete_account(req: Request, p: Principal = Depends(auth.recent_member)) -> dict[str, Any]:
    """Close an email account: conversations, records, uploads, then the name, email and password."""
    if not re.fullmatch(r"M\d{6}", p.sub):
        raise HTTPException(400, "This is a shared demo family, not an account. Its copy is removed automatically.")
    agent = _agent(req)
    outcome = await erase_user(ErasureContext(p.sub, agent), attempts=req.app.state.settings.erasure_attempts)
    if not outcome["complete"]:
        raise HTTPException(503, "Some data could not be deleted, so the account was kept. Please try again.")
    await sandbox.purge_domain(agent.deps.sql, p.sub)
    deleted = await _demo_accounts(req).delete(p.sub)
    await auth.revoke_subject(getattr(req.app.state, "redis", None), p.sub,
                              time.time() + req.app.state.settings.token_ttl_s, agent.deps.sql)
    return {"deleted": deleted, **outcome}


# ------------------------------------------------------------------------------- chat (member)
@app.post("/v1/chat")
async def chat(body: ChatIn, req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    _ensure_accepting(req)
    await _limit(req, p.sub)
    set_context(thread_id=body.thread_id or "", user_hash=user_hash(p.sub))
    return await _agent(req).run_turn(user_id=p.sub, thread_id=body.thread_id or f"t-{uuid.uuid4().hex[:10]}", message=body.message)


@app.post("/v1/chat/stream")
async def chat_stream(body: ChatIn, req: Request, p: Principal = Depends(auth.member)) -> StreamingResponse:
    _ensure_accepting(req)
    await _limit(req, p.sub)
    thread_id = body.thread_id or f"t-{uuid.uuid4().hex[:10]}"
    set_context(thread_id=thread_id, user_hash=user_hash(p.sub))

    async def gen() -> AsyncIterator[bytes]:
        async for chunk in _sse_replay.stream(
            _agent(req).thread_key(p.sub, thread_id),
            lambda: _agent(req).stream_turn(user_id=p.sub, thread_id=thread_id, message=body.message),
            last_event_id=req.headers.get("last-event-id"),
        ):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _pending_agent(
    body: ConfirmIn,
    req: Request,
    p: Principal = Depends(auth.member),
) -> Agent:
    agent = _agent(req)
    if not await agent.has_pending(p.sub, body.thread_id):
        raise HTTPException(409, "Nothing is waiting for confirmation on this thread.")
    return agent


@app.post("/v1/chat/confirm")
async def chat_confirm(
    body: ConfirmIn,
    p: Principal = Depends(auth.member),
    agent: Agent = Depends(_pending_agent),
) -> dict[str, Any]:
    return await agent.run_turn(user_id=p.sub, thread_id=body.thread_id, resume={"approved": body.approved})


@app.post("/v1/chat/confirm/stream")
async def chat_confirm_stream(
    body: ConfirmIn,
    p: Principal = Depends(auth.member),
    agent: Agent = Depends(_pending_agent),
) -> StreamingResponse:
    async def gen() -> AsyncIterator[bytes]:
        async for ev in agent.stream_turn(user_id=p.sub, thread_id=body.thread_id, resume={"approved": body.approved}):
            yield _sse(ev)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/v1/threads/{thread_id}")
async def get_thread(thread_id: str, req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    return await _agent(req).thread(p.sub, thread_id)


@app.post("/v1/feedback")
async def feedback(body: FeedbackIn, req: Request, p: Principal = Depends(auth.member)) -> dict[str, str]:
    traces = _agent(req).deps.traces
    if await trace_call(traces.owner, body.trace_id) != p.sub:
        raise HTTPException(404, "trace not found")
    await trace_call(traces.add_feedback, body.trace_id, body.rating, body.comment)
    _agent(req).event_exporter.emit({"type": "feedback", "user_id": p.sub, "rating": body.rating})
    return {"status": "ok"}


@app.get("/v1/feedback/review")
async def feedback_queue(req: Request, p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    """Thumbs-down turns waiting for a decision. A demo viewer sees only their own."""
    mine = _visible_to_viewer(p) if p.role == "viewer" else None
    rows = await trace_call(_agent(req).deps.traces.unreviewed, 50, user_ids=mine)
    return [{"trace_id": r["trace_id"], "message": r["body"]["query"], "intent": r["body"]["meta"].get("intent"),
             "answer": r["body"]["meta"].get("answer", ""), "comment": redact(r["comment"] or "").text,
             "tools": [s["name"] for s in r["body"]["spans"] if s["kind"] == "tool"]} for r in rows]


class FeedbackDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    message: str = Field("", max_length=1000)
    persona: Literal["U1001", "U1002", "U1003"] = "U1001"  # eval cases run on seed data only
    intent: str = Field("", max_length=40, pattern=r"^[a-z_]*$")
    must_contain: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=5)
    must_not_contain: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=5)


@app.post("/v1/feedback/review/{trace_id}")
async def feedback_decide(trace_id: str, body: FeedbackDecision, req: Request, p: Principal = Depends(auth.ops)) -> dict[str, Any]:
    traces = _agent(req).deps.traces
    if not await trace_call(traces.get, trace_id):
        raise HTTPException(404, "trace not found")
    case = None
    if body.decision == "approved":
        expect: dict[str, Any] = {k: v for k, v in (("intent", body.intent), ("must_contain", body.must_contain),
                                                    ("must_not_contain", body.must_not_contain)) if v}
        message = redact(body.message.strip()).text
        if not message or not expect:
            raise HTTPException(422, "An eval case needs the message and at least one expectation.")
        case = {"id": f"feedback-{trace_id[:12]}", "user": body.persona, "turns": [message], "expect": expect}
    await trace_call(traces.decide_feedback, trace_id, body.decision, case)
    return {"decision": body.decision, "case": case}


@app.get("/v1/feedback/cases")
async def feedback_cases(req: Request, p: Principal = Depends(auth.ops)) -> list[dict[str, Any]]:
    """Approved cases, for `python -m evals.feedback_drafts --pull` to add to the gate."""
    return await trace_call(_agent(req).deps.traces.eval_cases)


# ------------------------------------------------------------- outside MCP clients (read-only)
def _mcp(req: Request) -> Any:
    if getattr(req.app.state, "mcp", None) is None:
        raise HTTPException(404, "Connecting outside apps is not turned on here.")
    return req.app.state.mcp


def _access_labels(scopes: list[str]) -> list[str]:
    from ..mcp_gateway import SERVER_LABELS

    return [SERVER_LABELS.get(scope.removesuffix(":read"), scope) for scope in scopes]


@app.get("/v1/me/connections")
async def my_connections(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    provider = getattr(req.app.state, "mcp", None)
    if provider is None:
        return {"url": None, "connections": []}
    rows = await provider.connections(p.sub)
    return {"url": provider.resource_url, "connections": [{**row, "access": _access_labels(row["scopes"])} for row in rows]}


@app.delete("/v1/me/connections/{grant_id}")
async def remove_connection(grant_id: str, req: Request, p: Principal = Depends(auth.member)) -> dict[str, int]:
    removed = await _mcp(req).disconnect(p.sub, grant_id)
    if not removed:
        raise HTTPException(404, "No such connection.")
    return {"removed": removed}


@app.get("/v1/me/connections/requests/{request_id}")
async def connection_request(request_id: str, req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    found = await _mcp(req).request(request_id)
    if not found:
        raise HTTPException(404, "This connection request has expired. Start again from the other app.")
    client, params = found
    return {"client": client.client_name or "Unnamed client", "returns_to": params.redirect_uri.host or str(params.redirect_uri),
            "access": _access_labels(params.scopes or [])}


class ConnectionDecision(BaseModel):
    approve: bool


@app.post("/v1/me/connections/requests/{request_id}")
async def decide_connection(request_id: str, body: ConnectionDecision, req: Request,
                            p: Principal = Depends(auth.member)) -> dict[str, str]:
    gate = getattr(_agent(req), "consent_gate", None)
    if body.approve and gate is not None and await gate.blocks(p.sub):
        raise HTTPException(403, "Please accept Sahay's notice in the chat first.")
    redirect = await _mcp(req).decide(request_id, p.sub, body.approve)
    if redirect is None:
        raise HTTPException(404, "This connection request has expired. Start again from the other app.")
    return {"redirect_url": redirect}


@app.get("/v1/media/voice")
async def voice_support(req: Request, p: Principal = Depends(auth.member)) -> dict[str, bool]:
    """Whether recordings can be sent here; without a speech service the browser's own recognition is used."""
    s = req.app.state.settings
    return {"server": bool(s.stt_endpoint or s.stt_fallback_endpoint)}


@app.post("/v1/media/transcriptions")
async def transcribe_media(req: Request, file: UploadFile = File(...),
                          language: str | None = Form(None, pattern=r"^[a-z]{2}$"),
                          p: Principal = Depends(auth.member)) -> dict[str, str]:
    """Transcribe an authenticated upload without retaining the raw recording."""
    _ensure_accepting(req)
    await _limit(req, f"stt:{p.sub}")
    data = await file.read(req.app.state.settings.media_max_bytes + 1)
    if len(data) > req.app.state.settings.media_max_bytes:
        raise HTTPException(413, "Audio upload too large.")
    if not data:
        raise HTTPException(400, "Audio upload is empty.")
    from ..llm.stt_adapter import STTAdapter
    s = req.app.state.settings
    try:
        transcript = await STTAdapter(s.stt_endpoint, fallback_endpoint=s.stt_fallback_endpoint).transcribe(
            data, filename=file.filename or "audio.webm", language=language
        )
    except RuntimeError as exc:
        raise HTTPException(503, "Speech transcription is unavailable.") from exc
    return {"text": transcript.text, "language": transcript.language}


@app.post("/v1/media/synthesize")
async def synthesize_media(body: SynthesizeIn, req: Request, p: Principal = Depends(auth.member)) -> Response:
    _ensure_accepting(req)
    from ..llm.tts_adapter import TTSAdapter
    s = req.app.state.settings
    try:
        audio = await TTSAdapter(s.tts_endpoint, fallback_endpoint=s.tts_fallback_endpoint).synthesize(
            body.text, language=body.language, output_format=body.format
        )
    except RuntimeError as exc:
        raise HTTPException(503, "Speech synthesis is unavailable.") from exc
    return Response(audio.data, media_type=audio.content_type, headers={"Cache-Control": "no-store"})


@app.post("/v1/health/documents/draft")
async def document_draft(req: Request, file: UploadFile = File(...), p: Principal = Depends(auth.member)) -> dict[str, Any]:
    data = await file.read(req.app.state.settings.document_max_bytes + 1)
    agent = _agent(req)
    intake = agent.document_intake
    try:
        kind = intake.kind_of(file.content_type, data)
        found = None
        if can_read_photos(agent.deps.router):
            set_budget_context(p.sub, emergency=False)  # a read counts against the same daily limits as a chat
            try:
                if kind == "image":
                    found = await extract(agent.deps.router, image=(file.content_type or "image/jpeg", data))
                else:
                    found = await extract(agent.deps.router, text=await asyncio.to_thread(intake.pdf_text, data))
            except ExtractionUnavailable as exc:
                if kind == "image":
                    raise HTTPException(503, "The photo could not be read just now. Please try a PDF, or try later.") from exc
        return await asyncio.to_thread(intake.draft, p.sub, file.filename or "document.pdf", file.content_type, data, found)
    except ValueError as exc:
        raise HTTPException(400 if len(data) <= req.app.state.settings.document_max_bytes else 413, str(exc)) from exc


@app.post("/v1/health/documents/confirm")
async def document_confirm(body: DocumentConfirmIn, req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    agent = _agent(req)
    try:
        out = await asyncio.to_thread(agent.document_intake.confirm, p.sub, body.document_id)
    except KeyError as exc:
        raise HTTPException(404, "Document draft not found") from exc
    if not (body.medicines or body.results):
        return out
    known = await agent.deps.sql.fetch("domain", "SELECT name, city FROM users WHERE user_id=? UNION ALL "
                                       "SELECT name, city FROM demo_accounts WHERE id=?", (p.sub, p.sub))
    saved = await uploads.save_confirmed(agent.deps.sql, p.sub, known[0]["name"] if known else "You",
                                         known[0]["city"] if known else "", body.document_id,
                                         body.medicines or [], body.results or [])
    # the same database check the chat uses, on the record as it now stands
    check = await agent.deps.hub.call("get_medication_list", {}, user_id=p.sub, thread_id="ui-health")
    keys = ("duplicates", "interactions", "interaction_coverage", "coverage_note", "unchecked_medicines")
    return {**out, **saved, "safety": {k: check.result[k] for k in keys if k in check.result} if check.result else None}


# ------------------------------------------------------------------------------- health records (member)
HEALTH_MEMBER = Query(None, max_length=40, pattern=r"^[A-Za-z][A-Za-z .'-]*$")


@app.get("/v1/health/members")
async def health_members(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    tr = await _agent(req).deps.hub.call("list_care_members", {}, user_id=p.sub, thread_id="ui-health")
    return tr.result or {"members": [], "error": tr.error}


@app.get("/v1/health/overview")
async def health_overview(req: Request, member: str | None = HEALTH_MEMBER, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    """Same MCP tools, same consent checks as the chat: the UI gets no back door."""
    hub = _agent(req).deps.hub
    args = {"member": member} if member else {}
    out: dict[str, Any] = {}
    for key, tool in [("medications", "get_medication_list"), ("labs", "get_lab_trends"), ("brief", "get_visit_brief")]:
        tr = await hub.call(tool, args, user_id=p.sub, thread_id="ui-health")
        out[key] = tr.result if tr.result is not None else {"error": tr.error}
    return out


@app.get("/v1/me/data")
async def my_data(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    """Right of access (DPDP Act 2023 s.11): everything Sahay holds about this member, one JSON."""
    agent = _agent(req)
    export = await export_user(ErasureContext(p.sub, agent))
    stores = export["stores"]
    records = stores.get("account_records", {})
    profile = (records.get("profile") or [None])[0]
    return {
        "user_id": p.sub,
        "profile": {k: profile[k] for k in ("name", "city", "plan", "language")} if profile else None,
        **{k: records.get(k, []) for k in ("family_members", "consents_held", "medications", "lab_results", "orders",
                                           "claims", "lab_bookings", "reminders")},
        "conversation_threads": [t["thread_id"] for t in stores.get("conversation_checkpoints", [])],
        "complete": export["complete"],
        "failed_stores": export["failed_stores"],
        "stores": stores,
        "note": "Records you hold for family members are listed as consents; their own data belongs to them.",
    }


@app.delete("/v1/me/history")
async def erase_my_history(req: Request, p: Principal = Depends(auth.recent_member)) -> dict[str, Any]:
    """Right to erasure (DPDP Act 2023 s.12) for conversation data, across every registered store.
    Orders, claims and medical records stay (legal retention), and emergency tickets stay with ops."""
    agent = _agent(req)
    outcome = await erase_user(ErasureContext(p.sub, agent), attempts=agent.deps.settings.erasure_attempts)
    counts = {row["store"]: row["count"] for row in outcome["stores"]}
    return {
        "threads_erased": counts.get("conversation_checkpoints", 0),
        "traces_erased": counts.get("traces_and_feedback", 0),
        **outcome,
        "backup_erasure_window_days": agent.deps.settings.backup_retention_days,
    }


# ------------------------------------------------------------------------------- ops
def _page_size(limit: int) -> int:
    return max(1, min(limit, 200))


def _next_page(response: Response, cursor: str | None) -> None:
    """The list stays a plain array; the cursor for the next page travels in a header."""
    if cursor:
        response.headers["X-Next-Cursor"] = cursor


def _visible_to_viewer(p: Principal) -> list[str]:
    """The accounts a read-only demo visitor may see: their own copies of the demo families."""
    visitor = p.sub.removeprefix("viewer-")
    return [sandbox.sandbox_id(persona, visitor) for persona in sorted(DEMO_PERSONAS)]


@app.get("/v1/traces")
async def list_traces(req: Request, response: Response, limit: int = 50, before: str | None = None,
                      user_id: str | None = None, p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    traces, size = _agent(req).deps.traces, _page_size(limit)
    if p.role == "viewer":
        own = [row for account in _visible_to_viewer(p)
               for row in await trace_call(traces.list, size, user_id=account)]
        return sorted(own, key=lambda row: row["started_at"], reverse=True)[:size]
    rows = await trace_call(traces.list, size, before=before, user_id=user_id)
    _next_page(response, traces.cursor(rows[-1]) if len(rows) == size else None)
    return rows


@app.get("/v1/traces/{trace_id}")
async def get_trace(trace_id: str, req: Request) -> dict[str, Any]:
    # ops see every trace; a member may open the trace of their own turn (the chat side panel)
    s: Settings = req.app.state.settings
    tok = auth._bearer(req)
    if tok:
        principal = await asyncio.to_thread(auth.verify_principal, s, tok)
        await auth.check_session(getattr(req.app.state, "redis", None), principal,
                                 getattr(_agent(req).deps, "sql", None))  # signed-out tokens stay out
    else:
        principal = await auth.ops_view(req)  # ops key, or 401
    t = await trace_call(_agent(req).deps.traces.get, trace_id)
    if not t or (principal.role == "member" and t["user_id"] != principal.sub) or (
            principal.role == "viewer" and t["user_id"] not in _visible_to_viewer(principal)):
        raise HTTPException(404, "trace not found")
    return t


@app.get("/v1/traces/{trace_id}/otlp")
async def get_trace_otlp(trace_id: str, req: Request) -> dict[str, Any]:
    """The trace as OTLP/JSON (GenAI semantic conventions, privacy allow-list): POST it to any collector."""
    t = await get_trace(trace_id, req)
    mode = _agent(req).deps.router.mode
    return to_otlp(t, service_version=app.version, provider="sahay.offline" if mode == "offline" else mode)


@app.get("/v1/traces/{trace_id}/cost")
async def get_trace_cost(trace_id: str, req: Request) -> dict[str, Any]:
    return conversation_cost(await get_trace(trace_id, req))


@app.get("/v1/safety/rules", dependencies=[Depends(auth.ops_view)])
async def safety_rules() -> dict[str, Any]:
    return rules_catalog()


@app.get("/v1/handoffs")
async def handoffs(req: Request, response: Response, limit: int = 50, before: str | None = None,
                   p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    if p.role == "viewer":
        rows, _ = await store_call(_agent(req).deps.handoffs.page, _page_size(200))
        own = set(_visible_to_viewer(p))
        return [row for row in rows if row["user_id"] in own][:_page_size(limit)]
    rows, cursor = await store_call(_agent(req).deps.handoffs.page, _page_size(limit), before=before)
    _next_page(response, cursor)
    return rows


@app.post("/v1/handoffs/{ticket_id}/resolve", dependencies=[Depends(auth.ops)])
async def resolve_handoff(ticket_id: str, body: ResolveIn, req: Request) -> dict[str, Any]:
    if not await trace_call(_agent(req).deps.handoffs.resolve, ticket_id, body.note):
        raise HTTPException(404, "No open ticket with that id.")
    return {"ticket_id": ticket_id, "status": "resolved"}


@app.post("/v1/handoffs/{ticket_id}/reply", dependencies=[Depends(auth.ops)])
async def reply_handoff(ticket_id: str, body: ReplyIn, req: Request) -> dict[str, Any]:
    if not await trace_call(_agent(req).deps.handoffs.reply, ticket_id, body.message, body.close):
        raise HTTPException(404, "No open ticket with that id.")
    return {"ticket_id": ticket_id, "status": "resolved" if body.close else "open"}


@app.get("/v1/me/handoffs")
async def my_handoffs(req: Request, p: Principal = Depends(auth.member)) -> list[dict[str, Any]]:
    """The member's own requests: status and replies only, never the packet or the internal note."""
    rows = await store_call(_agent(req).deps.handoffs.for_user, p.sub)
    return [{"ticket_id": r["ticket_id"], "status": r["status"], "urgent": r["reason"].startswith("emergency:"),
             "created_at": r["created_at"], "replies": r["packet"].get("replies", [])} for r in rows]


@app.get("/v1/kb", dependencies=[Depends(auth.ops_view)])
async def kb(req: Request) -> dict[str, Any]:
    deps = _agent(req).deps
    docs: dict[str, dict[str, Any]] = {}
    for c in deps.index.chunks:
        d = docs.setdefault(c.doc_id, {"doc_id": c.doc_id, "title": c.title, "version": c.doc_version, "review_by": c.review_by,
                                       "effective_date": c.effective_date, "stale": c.is_stale(), "chunks": 0, "sections": []})
        d["chunks"] += 1
        d["sections"].append(c.heading_path)
    files = sorted(p.name for p in deps.settings.kb_dir.glob("*.md"))
    return {"kb_version": deps.kb_version, "embedder": deps.index.embedder.id, "files": files, "indexed_docs": list(docs.values()),
            "scheduled": deps.index.scheduled}


@app.post("/v1/kb/reindex", dependencies=[Depends(auth.ops)])
async def kb_reindex(req: Request) -> dict[str, Any]:
    deps = _agent(req).deps
    out = await asyncio.to_thread(deps.index.load_dir, deps.settings.kb_dir)
    return {**out, "kb_version": deps.kb_version}


@app.get("/v1/evals/latest", dependencies=[Depends(auth.ops_view)])
async def evals_latest(set: str = Query("golden", pattern="^(golden|heldout)$")) -> dict[str, Any]:  # noqa: A002
    # This file is backend/sahay/api/_handlers.py; reports live in backend/evals/reports.
    for p in sorted((Path(__file__).resolve().parents[2] / "evals" / "reports").glob("*.json"), reverse=True):
        rep = json.loads(p.read_text())
        if rep.get("set", "golden") == set and rep["metrics"]["cases"] > 10:  # skip --only debug runs
            return rep
    raise HTTPException(404, f"no {set} eval report yet; run `python -m evals.run_evals --set {set}`")


# ------------------------------------------------------------------------------- channels
@app.get("/v1/channels/whatsapp/webhook", dependencies=[Depends(public_rate_limit)])
async def wa_verify(req: Request) -> Response:
    """Meta's one-time subscription handshake."""
    q = req.query_params
    if q.get("hub.mode") == "subscribe" and hmac.compare_digest(
        (q.get("hub.verify_token") or "").encode(), req.app.state.settings.whatsapp_verify_token.encode()
    ):
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403, "verification failed")


@app.post("/v1/channels/whatsapp/webhook", dependencies=[Depends(webhook_rate_limit)])
async def wa_webhook(req: Request, background: BackgroundTasks) -> dict[str, str]:
    s: Settings = req.app.state.settings
    raw = await req.body()
    if s.whatsapp_app_secret:
        if not wa.verify_signature(s.whatsapp_app_secret, raw, req.headers.get("x-hub-signature-256")):
            raise HTTPException(401, "bad signature")
    elif s.env != "dev":
        raise HTTPException(503, "SAHAY_WHATSAPP_APP_SECRET is not configured")
    try:
        msgs = wa.parse(json.loads(raw))
    except (json.JSONDecodeError, AttributeError) as e:
        raise HTTPException(400, "malformed payload") from e
    if s.env not in {"dev", "demo"}:
        # Commit intake before returning 200. A crash or rollout after this point
        # leaves the message available to a separately deployed worker.
        accepted = await req.app.state.inbound_jobs.enqueue(msgs)
        return {"status": "accepted", "messages": str(accepted)}
    channel = req.app.state.channels.whatsapp

    async def work() -> None:
        for m in msgs:
            await channel.handle(m)

    # Meta wants a 200 within seconds and retries otherwise: acknowledge now, answer after.
    background.add_task(work)
    return {"status": "accepted", "messages": str(len(msgs))}


_DEMO_NUMBERS = (("919800000001", "Ananya", "U1001"), ("919800000002", "Rahul", "U1002"),
                 ("919800000003", "Fatima", "U1003"))


def _spare_number(p: Principal) -> str:
    """One unlinked number per visitor, so linking can be tried in the simulator."""
    return sandbox.sandbox_phone(f"spare-{p.sub.removeprefix('viewer-')}")


async def _viewer_numbers(req: Request, p: Principal) -> list[tuple[str, str, str]]:
    """(phone, name, account) for the visitor's own copies of the demo families, creating any missing."""
    visitor, sql = p.sub.removeprefix("viewer-"), _agent(req).deps.sql
    out = []
    for _, name, persona in _DEMO_NUMBERS:
        account = await sandbox.ensure_sandbox(sql, persona, visitor)
        out.append((sandbox.sandbox_phone(account), name, account))
    return out


@app.get("/v1/channels/whatsapp/numbers")
async def wa_numbers(req: Request, p: Principal = Depends(auth.ops_view)) -> list[dict[str, str]]:
    """Numbers the simulator may send from."""
    if p.role == "viewer":
        mine = [{"phone": phone, "who": f"{name} (your copy)"} for phone, name, _ in await _viewer_numbers(req, p)]
        return [*mine, {"phone": _spare_number(p), "who": "Spare number (not linked)"}]
    shared = [{"phone": phone, "who": f"{name} ({account})"} for phone, name, account in _DEMO_NUMBERS]
    return [*shared, {"phone": "911111111111", "who": "Unlinked number"}]


@app.post("/v1/channels/whatsapp/simulate")
async def wa_simulate(body: SimulateIn, req: Request, p: Principal = Depends(auth.ops_view)) -> dict[str, Any]:
    """Run one inbound WhatsApp message through the real channel code, synchronously."""
    if req.app.state.settings.env not in {"dev", "demo"}:
        # Outside dev and the synthetic demo this would let an operator speak as any member and confirm their writes.
        raise HTTPException(404, "Not found")
    if p.role == "viewer" and body.phone not in {_spare_number(p), *(n for n, _, _ in await _viewer_numbers(req, p))}:
        raise HTTPException(403, "In the public demo you can message only from your own demo numbers.")
    ch = req.app.state.channels
    ids = await ch.whatsapp.handle(wa.Inbound(msg_id=f"sim-{uuid.uuid4().hex[:10]}", phone=body.phone, text=body.text))
    outbox = {o["id"]: o for o in await store_call(ch.outbox.list, 100)}
    return {"replies": [outbox[i] for i in ids if i in outbox]}


@app.get("/v1/channels/outbox")
async def outbox(req: Request, response: Response, limit: int = 50, before: str | None = None,
                 p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    if p.role == "viewer":
        rows, _ = await store_call(req.app.state.channels.outbox.page, _page_size(200))
        own = set(_visible_to_viewer(p))
        spare = _spare_number(p)  # replies to it have no account until it is linked
        return [row for row in rows if row["user_id"] in own or row["recipient"] == spare][:_page_size(limit)]
    rows, cursor = await store_call(req.app.state.channels.outbox.page, _page_size(limit), before=before)
    _next_page(response, cursor)
    return rows


@app.get("/v1/channels/outbox/dead", dependencies=[Depends(auth.ops)])
async def outbox_dead(req: Request, response: Response, limit: int = 50,
                      before: str | None = None) -> list[dict[str, Any]]:
    """Messages that exhausted their delivery attempts and will not be sent."""
    rows, cursor = await store_call(req.app.state.channels.outbox.page, _page_size(limit), before=before, status="dead")
    _next_page(response, cursor)
    return rows


@app.get("/v1/reminders/due")
async def reminders_due(req: Request, p: Principal = Depends(auth.ops_view)) -> list[dict[str, Any]]:
    only = set(_visible_to_viewer(p)) if p.role == "viewer" else None
    due = await asyncio.to_thread(req.app.state.channels.reminders.due, None, only)
    return [{k: v for k, v in r.items() if k != "phone"} for r in due]


@app.post("/v1/reminders/run")
async def reminders_run(req: Request, p: Principal = Depends(auth.ops_view)) -> dict[str, Any]:
    only = set(_visible_to_viewer(p)) if p.role == "viewer" else None
    return await req.app.state.channels.reminders.sweep(only=only)


# ------------------------------------------------------------------------------- platform
@app.get("/v1/meta", dependencies=[Depends(auth.ops_view)])
async def meta(req: Request) -> dict[str, Any]:
    d = _agent(req).deps
    models = d.settings.model_tier_map(d.router.mode)
    return {"mode": d.router.mode, "models": models,
            "degradation_level": await d.router.degradation.get_level(),
            "prompt_version": d.settings.prompt_version, "kb_version": d.kb_version, "tools": sorted(d.hub.tools),
            "breakers": {k: v.state for k, v in d.router.breakers.items()},
            "storage": {"checkpoints": "postgres" if d.settings.database_url else "sqlite",
                        "cache": "redis" if d.settings.redis_url else "memory"},
            "dev_login": d.settings.dev_login,
            "build_sha": __import__("os").environ.get("SAHAY_BUILD_SHA", "unknown")}


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


async def _readiness(req: Request) -> tuple[bool, dict[str, bool]]:
    if getattr(req.app.state, "draining", False):
        return False, {"draining": False}
    d = _agent(req).deps
    checks: dict[str, bool] = {"knowledge_base": bool(d.index.chunks), "mcp": bool(d.hub.tools)}
    if req.app.state.settings.redis_url:
        try:
            checks["redis"] = bool(await _agent(req).redis.ping())
        except Exception:  # noqa: BLE001
            checks["redis"] = False
    if req.app.state.settings.database_url:
        try:
            async with asyncio.timeout(2):
                async with req.app.state.db_pool.connection(timeout=2) as conn:
                    await conn.execute("SELECT 1")
            checks["postgres"] = True
        except Exception:  # noqa: BLE001
            checks["postgres"] = False
    return all(checks.values()), checks


@app.get("/readyz")
async def readyz(req: Request) -> JSONResponse:
    ok, _ = await _readiness(req)
    return JSONResponse({"status": "ok" if ok else "not_ok"}, status_code=200 if ok else 503)


@app.get("/ops/readyz", dependencies=[Depends(auth.ops)])
async def readiness_detail(req: Request) -> JSONResponse:
    ok, checks = await _readiness(req)
    return JSONResponse({"ready": ok, "checks": checks}, status_code=200 if ok else 503)


@app.get("/metrics", dependencies=[Depends(auth.ops)])
async def prom() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
