"""Click every suggested button of every demo organisation, once, on a running service. Run it after each deploy.

    python -m evals.smoke https://your-api.example.com

It signs in as a demo visitor, so it changes only that visitor's own sample records, and it never confirms a write.
A button fails when the answer is an error, a refusal, or came from the fallback engine.
"""

from __future__ import annotations

import argparse
import sys
import time
import uuid
from typing import Any

import httpx

from sahay.tenancy.catalog import ORGS


def problem(reply: dict[str, Any]) -> str | None:
    """Why this reply is not good enough for a button that we put in front of a visitor, or None."""
    if reply.get("status") not in {"answered", "needs_confirmation", "escalated"}:
        return f"status {reply.get('status')}"
    if reply.get("degraded"):
        return "the fallback engine answered"
    if reply.get("abstained"):
        return "no answer"
    return None if str(reply.get("answer") or "").strip() else "empty answer"


def press(client: Any, org: str, prompt: str, headers: dict[str, str]) -> str | None:
    answer = client.post("/v1/chat", headers=headers, json={"message": prompt, "thread_id": f"smoke-{uuid.uuid4().hex[:8]}"})
    return f"HTTP {answer.status_code}" if answer.status_code != 200 else problem(answer.json())


def accept_notice(client: Any, headers: dict[str, str]) -> None:
    """A live service shows its notice before the first chat. The demo visitor accepts it, as a person would."""
    notice = client.get("/v1/me/disclaimer", headers=headers).json()
    if notice.get("required") and not notice.get("accepted"):
        client.post("/v1/me/disclaimer", headers=headers, json={"version": notice["version"]}).raise_for_status()


def run(client: Any, pause_s: float = 0.0) -> list[str]:
    failed: list[str] = []
    for org, spec in ORGS.items():
        session = client.post("/v1/auth/dev-login", json={"persona": "U1001", "org": org})
        session.raise_for_status()
        headers = {"Authorization": f"Bearer {session.json()['token']}"}
        accept_notice(client, headers)
        for prompt in spec.prompts:
            why = press(client, org, prompt, headers)
            print(f"{'FAIL' if why else 'ok':<5} {org:<12} {prompt}{f'  ({why})' if why else ''}", flush=True)
            if why:
                failed.append(f"{org}: {prompt}: {why}")
            time.sleep(pause_s)
    return failed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--pause", type=float, default=15.0, help="seconds between buttons; the free Gemini tier allows 15 calls a minute")
    a = ap.parse_args()
    with httpx.Client(base_url=a.url, timeout=90) as client:
        failed = run(client, a.pause)
    print(f"{len(failed)} button(s) failed" if failed else "Every button works")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
