"""An eval run must not be cut short by the per-user daily limit, or it scores the limit instead of the model."""

import sys

import evals.run_evals as run_evals


async def test_the_eval_run_lifts_the_daily_limits(monkeypatch):
    seen = {}

    class Stop(Exception):
        pass

    def build(settings, **kw):
        seen.update(tokens=settings.daily_user_token_budget, cost=settings.daily_user_cost_budget_usd)
        raise Stop

    monkeypatch.setattr(run_evals, "build_agent", build)
    monkeypatch.setattr(sys, "argv", ["run_evals"])
    try:
        await run_evals.main()
    except Stop:
        pass
    assert seen["tokens"] >= 10**9 and seen["cost"] >= 10**6
