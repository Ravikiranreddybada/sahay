"""FastAPI entrypoint. `uvicorn sahay.main:app --port 8000`"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import date
from importlib.metadata import version as package_version
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from .. import auth
from ..config import Settings, get_settings
from ..errors import install_error_handlers
from ..factory import build_agent, build_channels, create_redis_client, redis_security_valid
from ..health.extract import (
    LabValue,
    Medicine,
)
from ..obs.logging import configure_logging, request_context
from ..obs.sse import SSEReplayBuffer
from ..obs.tracing import request_arrived
from ..reliability.ratelimit import TokenBucket
from ..store import sandbox
from ..store.checkpoint import open_checkpointer
from ..store.demo_accounts import Account, DemoAccounts, EmailTaken
from ..store.erasure import retry_pending
from ..store.lock import verify as verify_lock
from ..store.retention import run_if_enabled
from ..store.sandbox import sweep_sandboxes
from ..tenancy import events, jobs
from ..tenancy.catalog import DEFAULT_ORG, ORGS
from ..tenancy.settings import scope_key
from .client_ip import client_ip, proxy_networks, public_rate_limit
from .idle import keep_awake, maintenance_due, note_visit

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
    org: str | None = Field(None, max_length=16, pattern=r"^[a-z]+$", description="a fictional demo organisation from /v1/orgs")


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


def check_platform(s: Settings) -> None:
    """Rules for a deployment that serves real clients."""
    if not s.platform_live:
        return
    if s.env == "demo":
        raise RuntimeError("SAHAY_PLATFORM_LIVE needs its own deployment and database, not the public demo")
    if s.mcp_public_url:
        raise RuntimeError("SAHAY_MCP_PUBLIC_URL is not supported with SAHAY_PLATFORM_LIVE")
    if s.env == "dev":
        return
    if not s.connection_keys:
        raise RuntimeError("SAHAY_CONNECTION_KEYS is required with SAHAY_PLATFORM_LIVE")
    if s.connection_keys == s.auth_secret or s.connection_keys == s.outbox_encryption_key:
        raise RuntimeError("SAHAY_CONNECTION_KEYS must not reuse another secret")


def check_settings(s: Settings) -> None:
    check_platform(s)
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
    app.state.last_visit = time.monotonic()
    proxy_networks(s.trusted_proxy_cidrs)  # a malformed range stops startup
    async with AsyncExitStack() as stack:
        # Durable conversation state: Postgres in prod (any replica can resume any thread,
        # including a paused confirmation), SQLite on a laptop.
        if s.database_url:
            from ..store.pool import create_pool

            app.state.db_pool = create_pool(s)
            await app.state.db_pool.open()
            stack.push_async_callback(app.state.db_pool.close)
        cp = await stack.enter_async_context(open_checkpointer(s, getattr(app.state, "db_pool", None)))
        if s.platform_live and s.database_url:
            await verify_lock(app.state.db_pool)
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
                hub=lambda: agent.deps.hub, allow=allow, sql=agent.deps.sql, base_url=s.mcp_public_url, web_url=s.web_public_url,
                documents=lambda: agent.deps.index.chunks)
            await stack.enter_async_context(gateway.session_manager.run())
        sweeper = asyncio.create_task(_reminder_loop(app, s.reminder_interval_s)) if s.env == "dev" and s.reminder_interval_s > 0 else None
        # Outside dev the worker process owns retention and erasure retries.
        maintenance = asyncio.create_task(_maintenance_loop(app)) if s.env in {"dev", "demo"} else None
        awake = (asyncio.create_task(keep_awake(s.keep_awake_url, s.keep_awake_from_hour, s.keep_awake_to_hour))
                 if s.env == "demo" and s.keep_awake_url else None)
        try:
            yield
        finally:
            app.state.draining = True
            if awake:
                awake.cancel()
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
    last_run = float("-inf")
    while True:
        await asyncio.sleep(every_s)
        now = time.monotonic()
        if not maintenance_due(now, app.state.last_visit, last_run):
            continue
        last_run = now
        agent = app.state.agent
        try:
            await retry_pending(agent)
            await sweep_sandboxes(agent)
            await events.run_once(agent.deps, app.state.channels.email, app.state.settings)
            await jobs.run_once(agent.deps, app.state.channels.email, app.state.settings)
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
    request_arrived()
    request_id = req.headers.get("x-request-id", "")
    if not request_id or len(request_id) > 128 or not request_id.isprintable():
        request_id = uuid.uuid4().hex
    traceparent = req.headers.get("traceparent", "")
    note_visit(req.app.state, req.url.path, time.monotonic())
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
def _demo_only(s: Settings) -> None:
    """The demo sign-ins exist on the demo and on a laptop, never on a platform that serves clients."""
    if not s.dev_login or s.platform_live:
        raise HTTPException(404, "Not found")


async def dev_login(body: LoginIn, req: Request) -> dict[str, Any]:
    """Public demo sign-in. Members are synthetic families; "ops" is read-only without the ops key."""
    s: Settings = req.app.state.settings
    _demo_only(s)
    await _limit(req, f"login:{client_ip(req)}")
    visitor, signed = sandbox.read_visitor(s.auth_secret, body.visitor)

    org = body.org or DEFAULT_ORG
    if org != DEFAULT_ORG and org not in ORGS:
        raise HTTPException(400, "Unknown demo organisation")
    scope = scope_key(visitor, org)

    def session(sub: str, role: str) -> dict[str, Any]:
        return {"token": auth.issue(s.auth_secret, sub, role, s.token_ttl_s, org), "role": role, "sub": sub, "visitor": signed, "org": org}

    if body.persona == "ops" and org != DEFAULT_ORG:
        return session(f"viewer-{scope}", "viewer")  # an organisation's console sees its own visitor only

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
    if org == DEFAULT_ORG and not _sandboxed(s):
        return session(body.persona, "member")
    return session(await sandbox.ensure_sandbox(_agent(req).deps.sql, body.persona, scope, org), "member")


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
    _demo_only(s)
    await _limit(req, f"login:{client_ip(req)}")
    try:
        account = await _demo_accounts(req).create(body.email, body.name, body.city, body.password)
    except EmailTaken as err:
        raise HTTPException(409, "An account with this email already exists. Log in instead.") from err
    return _account_session(s, account)


async def dev_signin(body: SigninIn, req: Request) -> dict[str, Any]:
    s: Settings = req.app.state.settings
    _demo_only(s)
    await _limit(req, f"login:{client_ip(req)}")
    account = await _demo_accounts(req).check(body.email, body.password)
    if account is None:
        raise HTTPException(401, "That email and password don't match an account.")
    return _account_session(s, account)


class NeonIn(BaseModel):
    token: str = Field(min_length=20, max_length=4096)


async def neon_signin(body: NeonIn, req: Request) -> dict[str, Any]:
    s: Settings = req.app.state.settings
    _demo_only(s)
    if not s.neon_auth_url:
        raise HTTPException(404, "Not found")
    await _limit(req, f"login:{client_ip(req)}")
    who = await asyncio.to_thread(auth.verify_neon, s.neon_auth_url, body.token)
    try:
        account = await _demo_accounts(req).social(who["email"], who["name"], who["sub"])
    except EmailTaken as err:
        raise HTTPException(409, "This email already has a password account. Log in with your password.") from err
    return _account_session(s, account)


class DevStaffIn(BaseModel):
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


async def dev_staff(body: DevStaffIn, req: Request) -> dict[str, Any]:
    """Laptop only: stands in for the identity provider, so the live console can be used without one."""
    s: Settings = req.app.state.settings
    if s.env != "dev" or not s.dev_login or not s.platform_live:
        raise HTTPException(404, "Not found")
    await _limit(req, f"login:{client_ip(req)}")
    email = body.email.casefold()
    sub = "dev-" + hashlib.sha256(email.encode()).hexdigest()[:16]
    return {"token": auth.issue(s.auth_secret, sub, "member", s.token_ttl_s, email=email), "role": "member", "sub": sub, "email": email}


if Settings().env == "dev":
    app.add_api_route("/v1/auth/dev-staff", dev_staff, methods=["POST"], dependencies=[Depends(public_rate_limit)])
if Settings().env in {"dev", "demo"}:
    app.add_api_route("/v1/auth/neon", neon_signin, methods=["POST"], dependencies=[Depends(public_rate_limit)])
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


# Route modules register on `app` when imported; the import order is the route order.
from . import account_routes  # noqa: E402, F401, I001
from . import chat_routes  # noqa: E402, F401, I001
from . import connection_routes  # noqa: E402, F401, I001
from . import records_routes  # noqa: E402, F401, I001
from . import ops_routes  # noqa: E402, F401, I001
from . import channel_routes  # noqa: E402, F401, I001
from . import status_routes  # noqa: E402, F401, I001
