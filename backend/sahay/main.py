"""FastAPI app factory and domain router assembly."""

from __future__ import annotations

from importlib.metadata import version as package_version

from fastapi import FastAPI
from starlette.middleware import Middleware

from .api import _handlers
from .api.routers import ROUTERS
from . import auth
from .config import Settings, get_settings
from .api._handlers import (
    RequestSizeLimitMiddleware,
    _ensure_accepting,
    _wait_for_drain,
    check_settings,
    cors_origins_for,
    get_trace,
    healthz,
    readyz,
    wa_verify,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an app with domain routers and settings-derived middleware."""
    selected = settings or get_settings()
    built = FastAPI(
        title="Sahay API",
        version=package_version("sahay"),
        lifespan=_handlers.lifespan,
    )
    built.exception_handlers.update(_handlers.app.exception_handlers)
    built.user_middleware = []
    for middleware in reversed(_handlers.app.user_middleware):
        options = dict(middleware.kwargs)
        if middleware.cls.__name__ == "CORSMiddleware":
            options["allow_origins"] = _handlers.cors_origins_for(selected)
        built.user_middleware.insert(0, Middleware(middleware.cls, *middleware.args, **options))
    for router in ROUTERS:
        built.router.routes.extend(router.routes)
    return built


app = create_app()
