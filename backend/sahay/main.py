"""FastAPI app factory and domain router assembly."""

from __future__ import annotations

from importlib.metadata import version as package_version

from fastapi import FastAPI
from starlette.middleware import Middleware

from . import auth  # noqa: F401 - re-exported
from .api import _handlers
from .api._handlers import (  # noqa: F401 - public names of `sahay.main`, imported by tests and tooling
    RequestSizeLimitMiddleware,
    _ensure_accepting,
    _wait_for_drain,
    check_settings,
    cors_origins_for,
)
from .api.channel_routes import wa_verify  # noqa: F401
from .api.ops_routes import get_trace  # noqa: F401
from .api.routers import ROUTERS
from .api.status_routes import (
    healthz,  # noqa: F401
    readyz,  # noqa: F401
)
from .config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an app with domain routers and settings-derived middleware."""
    selected = settings or get_settings()
    # the public demo does not publish its API surface
    public = selected.env != "demo"
    built = FastAPI(
        title="Sahay API",
        version=package_version("sahay"),
        lifespan=_handlers.lifespan,
        docs_url="/docs" if public else None,
        redoc_url="/redoc" if public else None,
        openapi_url="/openapi.json" if public else None,
    )
    built.exception_handlers.update(_handlers.app.exception_handlers)
    built.user_middleware = []
    for middleware in reversed(_handlers.app.user_middleware):
        options = dict(middleware.kwargs)
        if getattr(middleware.cls, "__name__", "") == "CORSMiddleware":
            options["allow_origins"] = _handlers.cors_origins_for(selected)
        built.user_middleware.insert(0, Middleware(middleware.cls, *middleware.args, **options))  # type: ignore[arg-type]
    for router in ROUTERS:
        built.router.routes.extend(router.routes)
    return built


app = create_app()
