"""What a live client used in the last 30 days, and its limits. Counts only: no question and no patient is named."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..auth import Principal
from ..tenancy import live, usage
from .people_routes import live_admin

router = APIRouter(prefix="/v1/org")
DAYS = 30


@router.get("/usage")
async def org_usage(req: Request, p: Principal = Depends(live_admin)) -> dict[str, Any]:
    sql, s = req.app.state.agent.deps.sql, req.app.state.settings
    days = await usage.recent(sql, p.org, DAYS)
    own = await live.limits(sql, p.org)
    fields = ("turns", "calls", "tokens_in", "tokens_out", "cost_usd")
    return {
        "days": days, "period_days": DAYS, "total": {f: sum(day[f] for day in days) for f in fields},
        "limits": {name: own.get(name, getattr(s, f"org_{name}")) for name in ("turns_per_min", "max_inflight", "daily_tokens", "daily_cost_usd")},
    }
