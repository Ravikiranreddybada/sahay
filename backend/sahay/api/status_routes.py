"""Service information and health checks."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import Depends, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .. import auth
from ._handlers import _agent, app

log = logging.getLogger("sahay.status")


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
        except Exception as exc:  # noqa: BLE001 - the check reports it
            log.warning("redis is not ready: %s", type(exc).__name__)
            checks["redis"] = False
    if req.app.state.settings.database_url:
        try:
            async with asyncio.timeout(2):
                async with req.app.state.db_pool.connection(timeout=2) as conn:
                    await conn.execute("SELECT 1")
            checks["postgres"] = True
        except Exception as exc:  # noqa: BLE001 - the check reports it
            log.warning("postgres is not ready: %s", type(exc).__name__)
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
