"""The chat on a client's own website. Everybody can use it, so it knows nobody.

It answers from the client's approved documents and it finds an emergency. It has no tool, no record, no memory of the
last question, and it keeps no question. The page that shows it may stand only on the addresses that the client saved.
"""

from __future__ import annotations

import json
import re
import secrets
import time
from typing import Any
from urllib.parse import urlsplit

from ..agent.deps import PINNED_CHUNKS
from ..agent.schemas import AnswerOut
from ..agent.texts import ABSTAIN_TEXT
from ..agent.verify import CITE, verify_draft
from ..context.budget import assemble
from ..llm.offline_llm import score_intents
from ..llm.router import BudgetExceeded
from ..llm.structured import StructuredOutputError, structured
from ..reliability.budget import set_budget_context
from ..safety.guardrail import SAFE_REFUSAL, Guardrail
from ..safety.injection import injection_score
from ..safety.pii import redact
from ..safety.triage import EMERGENCY_MESSAGES, UNSUPPORTED_LANGUAGE_MESSAGE, triage, unsupported_script, with_helplines
from ..safety.urgency import UrgencyCheck, model_raises_urgency
from ..store.sql import SqlBackend
from ..store.tenant import every_org
from . import routing, settings, usage
from .clock import now_india

MAX_ORIGINS = 10
DAILY_LIMIT = 500
_HOST = re.compile(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
NOTE = ("A visitor of the public website asks. You do not know who they are and you see no records. If they ask about their own appointment, "
        "medicine, report or bill, say that you cannot see it here and that they must sign in or contact the organisation. "
        "Do not diagnose, and do not suggest a medicine or a dose. Do not offer to do or book anything.")
UNKNOWN = "I could not find this in the approved documents. Please contact the organisation."
LIMIT = "This chat has reached its limit for today. Please contact the organisation. In an emergency, call 112."
SLOW = "I need a little more time to check that. Please try again in a moment."


def clean_origin(text: str) -> str:
    """One website address, as a browser writes it: https, a name, no path. It goes into a security header, so nothing else may pass."""
    text = text.strip().rstrip("/").casefold()
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        raise ValueError("not a website address") from None
    host = parts.hostname or ""
    if text != f"https://{host}{f':{port}' if port else ''}" or not _HOST.fullmatch(host):
        raise ValueError("not a website address")
    return text


async def get(sql: SqlBackend, org_id: str) -> dict[str, Any] | None:
    rows = await sql.fetch("domain", "SELECT public_key, origins, enabled, daily_limit, day, used FROM widgets WHERE org_id=?", (org_id,))
    if not rows:
        return None
    row = rows[0]
    return {"key": row["public_key"], "origins": json.loads(row["origins"]), "enabled": bool(row["enabled"]), "daily_limit": row["daily_limit"],
            "used_today": row["used"] if row["day"] == _today() else 0}


async def save(sql: SqlBackend, org_id: str, sub: str, origins: list[str], enabled: bool, daily_limit: int) -> None:
    await sql.execute(
        "domain", "INSERT INTO widgets (org_id, public_key, origins, enabled, daily_limit, updated_by, updated_at) VALUES (?,?,?,?,?,?,?) "
        "ON CONFLICT (org_id) DO UPDATE SET origins=excluded.origins, enabled=excluded.enabled, daily_limit=excluded.daily_limit, "
        "updated_by=excluded.updated_by, updated_at=excluded.updated_at",
        (org_id, "wk_" + secrets.token_urlsafe(18), json.dumps(origins), int(enabled), daily_limit, sub, time.time()))


async def by_key(sql: SqlBackend, key: str) -> tuple[str, list[str]] | None:
    """The client behind a key and its website addresses. A switched-off chat looks like a wrong key."""
    with every_org():
        rows = await sql.fetch("domain", "SELECT org_id, origins FROM widgets WHERE public_key=? AND enabled=1", (key,))
    return (rows[0]["org_id"], json.loads(rows[0]["origins"])) if rows else None


def _today() -> str:
    return now_india().date().isoformat()


async def _count(sql: SqlBackend, org_id: str) -> bool:
    """Count one question, or say that the limit of the day is reached. One statement, so two questions cannot share the last place."""
    today = _today()
    return bool(await sql.execute("domain", "UPDATE widgets SET used = CASE WHEN day=? THEN used+1 ELSE 1 END, day=? "
                                  "WHERE org_id=? AND enabled=1 AND (day<>? OR used<daily_limit)", (today, today, org_id, today)))


def said(answer: str, *, emergency: bool = False, sources: list[str] | None = None) -> dict[str, Any]:
    return {"answer": answer, "emergency": emergency, "sources": sources or []}


def urgent(message: str) -> dict[str, Any] | None:
    """The fixed emergency rules. They run before every limit, so a busy chat still says what to do."""
    danger = triage(redact(message).text)
    return said(EMERGENCY_MESSAGES.get(danger.category or "", EMERGENCY_MESSAGES["default"]), emergency=True) if danger.emergency else None


async def answer(deps: Any, org_id: str, visitor: str, message: str) -> dict[str, Any]:
    s, text = deps.settings, redact(message).text
    if unsupported_script(text):
        return said(UNSUPPORTED_LANGUAGE_MESSAGE)
    if not await _count(deps.sql, org_id):
        return said(LIMIT)
    await usage.add(deps.sql, org_id, turns=1)
    await deps.clients.enter(org_id)
    set_budget_context(f"widget:{org_id}:{visitor}", emergency=False)
    check = await model_raises_urgency(deps.router, text) if s.emergency_model_check_enabled else UrgencyCheck()
    if check.category:
        return said(EMERGENCY_MESSAGES.get(check.category, EMERGENCY_MESSAGES["default"]), emergency=True)
    reply = await _ordinary(deps, org_id, text)
    return {**reply, "answer": with_helplines(reply["answer"], asked_about=triage(text).asked_about, unchecked=check.unavailable)}


async def _ordinary(deps: Any, org_id: str, text: str) -> dict[str, Any]:
    s = deps.settings
    if injection_score(text)[0] >= 0.5:
        return said(SAFE_REFUSAL)
    if s.guardrail_enabled and await Guardrail(s.guardrail_endpoint, timeout_s=s.guardrail_timeout_s, fail_closed=s.guardrail_fail_closed).flagged(text):
        return said(SAFE_REFUSAL)
    return await _from_documents(deps, org_id, text)


async def _evidence(deps: Any, org_id: str, text: str) -> tuple[str, list[dict[str, Any]]]:
    s, scores = deps.settings, score_intents(text)
    if scores and max(scores, key=lambda k: scores[k]) in PINNED_CHUNKS:
        return "medical_advice", [{**c.to_evidence(), "score": 1.0} for c in deps.rules_for(org_id, "medical_advice")]
    hits = await deps.search(org_id, text, top_k=s.retrieval_top_k, candidates=s.retrieval_candidates)
    return "policy_faq", [{**h.chunk.to_evidence(), "score": h.score} for h in hits if h.score >= s.min_retrieval_score]


async def _from_documents(deps: Any, org_id: str, text: str) -> dict[str, Any]:
    intent, evidence = await _evidence(deps, org_id, text)
    if not evidence:
        return said(UNKNOWN)
    ctx = assemble(query=text, budget=deps.settings.context_budget_tokens, tool_results=[], evidence=evidence, profile=None, memory=[],
                   summary=None, notes=[NOTE])
    system = "\n\n".join([deps.prompts["system"], deps.prompts["answer"], routing.persona(await settings.load(deps.sql, "", org_id))])
    try:
        out = await structured(deps.router, AnswerOut, tier="smart", system=system, task="answer", max_tokens=500,
                               messages=[{"role": "user", "content": f"CONTEXT:\n{ctx.text}\n\nUSER MESSAGE:\n{text}"}],
                               hints={"query": text, "intent": intent, "read_only": False, "can_book": False, "tool_results": [],
                                      "evidence": [e for e in evidence if e["id"] in set(ctx.included)]})
    except BudgetExceeded:
        return said(LIMIT)
    except StructuredOutputError:
        return said(ABSTAIN_TEXT)
    if out.abstained or not verify_draft(out.model_dump(), ctx.grounding, ctx.included, False)["ok"]:
        return said(UNKNOWN)
    cited = {*out.citations, *CITE.findall(out.answer)}
    plain = re.sub(r"[ \t]+(?=[.,;:!?])", "", re.sub(r"[ \t]{2,}", " ", CITE.sub("", out.answer))).strip()
    return said(plain, sources=list(dict.fromkeys(e["title"] for e in evidence if e["id"] in cited)))


async def shown(sql: SqlBackend, org_id: str) -> dict[str, Any]:
    """What the page around the chat needs. Nothing here is secret."""
    org = await settings.load(sql, "", org_id)
    return {"name": org["name"], "accent_hex": org["accent_hex"]}
