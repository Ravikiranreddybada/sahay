"""Domain routers assembled by the application factory."""

from fastapi import APIRouter

from .. import (
    _handlers,
    alert_routes,
    app_routes,
    brief_share_routes,
    document_routes,
    med_reminder_routes,
    memory_routes,
    org_connection_routes,
    org_report_routes,
    org_routes,
    patient_routes,
    people_routes,
    report_link_routes,
    report_routes,
    usage_routes,
)
from . import auth, channels, chat, consents, health_records, meta, ops, rights

ROUTERS: tuple[APIRouter, ...] = (
    auth.router,
    chat.router,
    health_records.router,
    ops.router,
    channels.router,
    rights.router,
    meta.router,
    consents.router,
    med_reminder_routes.router,
    brief_share_routes.router,
    memory_routes.router,
    org_routes.router,
    document_routes.router,
    people_routes.router,
    patient_routes.router,
    report_routes.router,
    report_link_routes.router,
    alert_routes.router,
    app_routes.router,
    org_report_routes.router,
    usage_routes.router,
    org_connection_routes.router,
)


def _router_for(path: str) -> APIRouter:
    if path.startswith("/v1/auth") or path == "/v1/me":
        return auth.router
    if path.startswith(("/v1/chat", "/v1/threads", "/v1/feedback", "/v1/media")):
        return chat.router
    if path.startswith("/v1/health/"):
        return health_records.router
    if path in ("/v1/me/data", "/v1/me/history"):
        return rights.router
    if path.startswith(("/v1/traces", "/v1/safety", "/v1/handoffs", "/v1/kb", "/v1/evals", "/v1/channels/outbox")) or path == "/v1/reminders/due":
        return ops.router
    if path.startswith("/v1/channels") or path == "/v1/reminders/run":
        return channels.router
    return meta.router


for route in _handlers.app.routes:
    if getattr(route, "include_in_schema", False):
        _router_for(getattr(route, "path", "")).routes.append(route)

__all__ = ["ROUTERS"]
