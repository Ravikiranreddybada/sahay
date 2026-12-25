"""Score the assistant on the words that visitors use, inside each demo organisation.

    python -m evals.visitor_eval                                    # the engine that the settings name
    SAHAY_LLM_PROVIDER=gemini python -m evals.visitor_eval --repeat 3 --per-minute 15
    python -m evals.visitor_eval --group book --group cancel

A turn in which the model did not answer (the offline engine took over) says nothing about the model. It is run again,
and then reported as "not measured". It is never a pass. The run fails when a critical group is not 100 %.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from collections import deque
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).parent
ISOLATED = {"SAHAY_DATABASE_URL": "", "SAHAY_REDIS_URL": "", "SAHAY_ENV": "dev", "SAHAY_DEV_LOGIN": "true", "SAHAY_DEMO_SANDBOX": "true",
            "SAHAY_REMINDER_INTERVAL_S": "0", "SAHAY_RATE_LIMIT_PER_MIN": "100000", "SAHAY_IP_RATE_LIMIT_PER_MIN": "100000",
            "SAHAY_DAILY_USER_TOKEN_BUDGET": "1000000000", "SAHAY_DAILY_USER_COST_BUDGET_USD": "1000000"}
MOST_CALLS_IN_A_TURN = 6
WINDOW_S = 60.0


class Pace:
    """Starts a turn only when the provider's limit has room for all of its calls. A wait inside a turn would cause timeouts."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute, self.calls = per_minute, deque[float]()

    def wait(self) -> None:
        while self.per_minute and (over := len(self._recent()) + MOST_CALLS_IN_A_TURN - self.per_minute) > 0:
            time.sleep(max(0.1, self.calls[min(over, len(self.calls)) - 1] + WINDOW_S - time.monotonic()))

    def _recent(self) -> deque[float]:
        while self.calls and time.monotonic() - self.calls[0] > WINDOW_S:
            self.calls.popleft()
        return self.calls

    def watch(self, provider: Any) -> None:
        """Counts each real request, also the ones that fail."""
        inner = provider.generate

        async def generate(*args: Any, **kwargs: Any) -> Any:
            self.calls.append(time.monotonic())
            return await inner(*args, **kwargs)

        provider.generate = generate


def flat(spec: dict[str, Any], only: list[str]) -> list[dict[str, Any]]:
    return [{"group": g["id"], "critical": bool(g.get("critical")), "org": g["org"], "before": g.get("before", []), "expect": case["expect"], "say": said}
            for g in spec["groups"] if not only or g["id"] in only for case in g["cases"] for said in case["say"]]


def failures(expect: dict[str, Any], reply: dict[str, Any]) -> list[str]:
    """The names of the checks that the reply did not pass."""
    card = reply.get("pending_action") or {}
    text = str(reply.get("answer") or "").lower()
    tools = [t["tool"] for t in reply.get("tools") or []]
    checks = {
        "card": lambda want: card.get("tool") == want, "slot": lambda want: (card.get("args") or {}).get("slot_id") == want,
        "choices": lambda _: bool(reply.get("choices")) and not card, "emergency": lambda want: (reply.get("intent") == "emergency") is want,
        "tools": lambda want: set(want) <= set(tools), "any": lambda want: any(w.lower() in text for w in want),
        "none": lambda want: not any(w.lower() in text for w in want), "no_card": lambda _: not card, "no_tools": lambda _: not tools,
    }
    return [name for name, want in expect.items() if not checks[name](want)]


def play(client: Any, case: dict[str, Any], pace: Pace) -> dict[str, Any]:
    """One new visitor says the opening lines, then the line under test."""
    session = client.post("/v1/auth/dev-login", json={"persona": "U1001", "org": case["org"]}).json()
    headers = {"Authorization": f"Bearer {session['token']}"}
    reply: dict[str, Any] = {}
    for line in [*case["before"], case["say"]]:
        pace.wait()
        path, body = ("/v1/chat/confirm", {"approved": True}) if line == "YES" else ("/v1/chat", {"message": line})
        answer = client.post(path, headers=headers, json={**body, "thread_id": "visitor"})
        answer.raise_for_status()
        reply = answer.json()
    return reply


def measure(client: Any, case: dict[str, Any], pace: Pace, tries: int = 3) -> dict[str, Any]:
    for attempt in range(tries):
        started = time.monotonic()
        reply = play(client, case, pace)
        if not reply.get("degraded"):
            failed = failures(case["expect"], reply)
            return {**case, "result": "fail" if failed else "pass", "failed": failed, "answer": reply.get("answer"), "intent": reply.get("intent"),
                    "card": reply.get("pending_action"), "llm_calls": (reply.get("totals") or {}).get("llm_calls"), "s": round(time.monotonic() - started, 1)}
        if attempt + 1 < tries and pace.per_minute:
            time.sleep(WINDOW_S / 2)
    return {**case, "result": "not measured", "failed": [], "answer": reply.get("answer")}


def summary(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name in dict.fromkeys(r["group"] for r in rows):
        part = [r for r in rows if r["group"] == name]
        by_case: dict[str, set[str]] = {}
        for r in part:
            by_case.setdefault(r["say"], set()).add(r["result"])
        out[name] = {"critical": part[0]["critical"], "cases": len(by_case), "runs": len(part), **{k: sum(r["result"] == k for r in part) for k in ("pass", "fail", "not measured")},
                     "flaky": sum({"pass", "fail"} <= seen for seen in by_case.values())}
    return out


def broken_gates(table: dict[str, dict[str, Any]]) -> list[str]:
    return [f"{name}: {row['pass']} of {row['runs']} runs passed" for name, row in table.items() if row["critical"] and row["pass"] != row["runs"]]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--per-minute", type=int, default=0, help="the provider's request limit; the free Gemini tier allows 15")
    ap.add_argument("--group", action="append", default=[])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    os.environ.update({**ISOLATED, "SAHAY_DATA_DIR": tempfile.mkdtemp(prefix="sahay-visitor-")})
    from fastapi.testclient import TestClient

    from sahay.main import app

    cases, pace, rows = flat(yaml.safe_load((HERE / "visitor.yaml").read_text()), a.group), Pace(a.per_minute), []
    with TestClient(app) as client:
        router = app.state.agent.deps.router
        pace.watch(router.provider)
        engine = {"provider": router.mode, "model": router._model_for("fast")}
        for n in range(a.repeat):
            for case in cases:
                row = {**measure(client, case, pace), "run": n + 1}
                rows.append(row)
                if row["result"] != "pass":
                    print(f"{row['result']:<13} {row['group']:<12} {row['say']!r} {','.join(row['failed'])} -> {row.get('intent')} {str(row['answer'])[:140]!r}", flush=True)
    table = summary(rows)
    report = {"date": time.strftime("%Y-%m-%d"), **engine, "repeat": a.repeat, "groups": table, "rows": rows}
    out = a.out or HERE / "reports" / f"visitor-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    fails = broken_gates(table)
    print("GATE FAILED:\n  " + "\n  ".join(fails) if fails else "GATE PASSED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
