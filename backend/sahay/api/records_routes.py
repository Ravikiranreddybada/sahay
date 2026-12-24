"""Voice, documents, health records and data rights."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response

from .. import auth
from ..auth import Principal
from ..health.extract import (
    ExtractionUnavailable,
    can_read_photos,
    extract,
)
from ..health.fhir import export_bundle, parse_bundle
from ..reliability.budget import set_budget_context
from ..store import uploads
from ..store.erasure import Context as ErasureContext
from ..store.erasure import erase_user, export_user
from ._handlers import DocumentConfirmIn, SynthesizeIn, _agent, _ensure_accepting, _limit, app


@app.get("/v1/media/voice")
async def voice_support(req: Request, p: Principal = Depends(auth.member)) -> dict[str, bool]:
    """Whether recordings can be sent here; without a speech service the browser's own recognition is used."""
    s = req.app.state.settings
    return {"server": bool(s.stt_endpoint or s.stt_fallback_endpoint)}


@app.post("/v1/media/transcriptions")
async def transcribe_media(req: Request, file: UploadFile = File(...),
                          language: str | None = Form(None, pattern=r"^[a-z]{2}$"),
                          p: Principal = Depends(auth.member)) -> dict[str, str]:
    """Transcribe an authenticated upload without retaining the raw recording."""
    _ensure_accepting(req)
    await _limit(req, f"stt:{p.sub}")
    data = await file.read(req.app.state.settings.media_max_bytes + 1)
    if len(data) > req.app.state.settings.media_max_bytes:
        raise HTTPException(413, "Audio upload too large.")
    if not data:
        raise HTTPException(400, "Audio upload is empty.")
    from ..llm.stt_adapter import STTAdapter
    s = req.app.state.settings
    try:
        transcript = await STTAdapter(s.stt_endpoint, fallback_endpoint=s.stt_fallback_endpoint).transcribe(
            data, filename=file.filename or "audio.webm", language=language
        )
    except RuntimeError as exc:
        raise HTTPException(503, "Speech transcription is unavailable.") from exc
    return {"text": transcript.text, "language": transcript.language}


@app.post("/v1/media/synthesize")
async def synthesize_media(body: SynthesizeIn, req: Request, p: Principal = Depends(auth.member)) -> Response:
    _ensure_accepting(req)
    from ..llm.tts_adapter import TTSAdapter
    s = req.app.state.settings
    try:
        audio = await TTSAdapter(s.tts_endpoint, fallback_endpoint=s.tts_fallback_endpoint).synthesize(
            body.text, language=body.language, output_format=body.format
        )
    except RuntimeError as exc:
        raise HTTPException(503, "Speech synthesis is unavailable.") from exc
    return Response(audio.data, media_type=audio.content_type, headers={"Cache-Control": "no-store"})


@app.post("/v1/health/documents/draft")
async def document_draft(req: Request, file: UploadFile = File(...), p: Principal = Depends(auth.demo_member)) -> dict[str, Any]:
    data = await file.read(req.app.state.settings.document_max_bytes + 1)
    agent = _agent(req)
    intake = agent.document_intake
    try:
        kind = intake.kind_of(file.content_type, data)
        found = None
        if kind == "fhir":  # parsed by code, not read by a model
            found = await asyncio.to_thread(parse_bundle, data)
        elif can_read_photos(agent.deps.router):
            set_budget_context(p.sub, emergency=False)  # a read counts against the same daily limits as a chat
            try:
                if kind == "image":
                    found = await extract(agent.deps.router, image=(file.content_type or "image/jpeg", data))
                else:
                    found = await extract(agent.deps.router, text=await asyncio.to_thread(intake.pdf_text, data))
            except ExtractionUnavailable as exc:
                if kind == "image":
                    raise HTTPException(503, "The photo could not be read just now. Please try a PDF, or try later.") from exc
        return await asyncio.to_thread(intake.draft, p.sub, file.filename or "document.pdf", file.content_type, data, found)
    except ValueError as exc:
        raise HTTPException(400 if len(data) <= req.app.state.settings.document_max_bytes else 413, str(exc)) from exc


@app.post("/v1/health/documents/confirm")
async def document_confirm(body: DocumentConfirmIn, req: Request, p: Principal = Depends(auth.demo_member)) -> dict[str, Any]:
    agent = _agent(req)
    try:
        out = await asyncio.to_thread(agent.document_intake.confirm, p.sub, body.document_id)
    except KeyError as exc:
        raise HTTPException(404, "Document draft not found") from exc
    if not (body.medicines or body.results):
        return out
    known = await agent.deps.sql.fetch("domain", "SELECT name, city FROM users WHERE user_id=? UNION ALL "
                                       "SELECT name, city FROM demo_accounts WHERE id=?", (p.sub, p.sub))
    saved = await uploads.save_confirmed(agent.deps.sql, p.sub, known[0]["name"] if known else "You",
                                         known[0]["city"] if known else "", body.document_id,
                                         body.medicines or [], body.results or [])
    # the same database check the chat uses, on the record as it now stands
    check = await agent.deps.hub.call("get_medication_list", {}, user_id=p.sub, thread_id="ui-health")
    keys = ("duplicates", "interactions", "interaction_coverage", "coverage_note", "unchecked_medicines")
    return {**out, **saved, "safety": {k: check.result[k] for k in keys if k in check.result} if check.result else None}


# ------------------------------------------------------------------------------- health records (member)
HEALTH_MEMBER = Query(None, max_length=40, pattern=r"^[A-Za-z][A-Za-z .'-]*$")


@app.get("/v1/health/members")
async def health_members(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    tr = await _agent(req).deps.hub.call("list_care_members", {}, user_id=p.sub, thread_id="ui-health")
    return tr.result or {"members": [], "error": tr.error}


@app.get("/v1/health/overview")
async def health_overview(req: Request, member: str | None = HEALTH_MEMBER, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    """Same MCP tools, same consent checks as the chat: the UI gets no back door."""
    hub = _agent(req).deps.hub
    args = {"member": member} if member else {}
    parts = {"medications": "get_medication_list", "labs": "get_lab_trends", "brief": "get_visit_brief"}
    found = await asyncio.gather(*(hub.call(tool, args, user_id=p.sub, thread_id="ui-health") for tool in parts.values()))
    return {key: tr.result if tr.result is not None else {"error": tr.error} for key, tr in zip(parts, found, strict=True)}


@app.get("/v1/me/fhir")
async def my_fhir(req: Request, response: Response, p: Principal = Depends(auth.demo_member)) -> dict[str, Any]:
    """The member's own records, and their children's vaccines, as a FHIR R4 bundle."""
    await _limit(req, f"export:{p.sub}")
    response.headers["Content-Disposition"] = 'attachment; filename="sahay-records.fhir.json"'
    response.headers["Cache-Control"] = "no-store"
    return await export_bundle(_agent(req).deps.sql, p.sub)


@app.get("/v1/me/data")
async def my_data(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    """Right of access (DPDP Act 2023 s.11): everything Sahay holds about this member, one JSON."""
    agent = _agent(req)
    export = await export_user(ErasureContext(p.sub, agent))
    stores = export["stores"]
    records = stores.get("account_records", {})
    profile = (records.get("profile") or [None])[0]
    return {
        "user_id": p.sub,
        "profile": {k: profile[k] for k in ("name", "city", "plan", "language")} if profile else None,
        **{k: records.get(k, []) for k in ("family_members", "consents_held", "medications", "lab_results", "orders",
                                           "claims", "lab_bookings", "reminders")},
        "conversation_threads": [t["thread_id"] for t in stores.get("conversation_checkpoints", [])],
        "complete": export["complete"],
        "failed_stores": export["failed_stores"],
        "stores": stores,
        "note": "Records you hold for family members are listed as consents; their own data belongs to them.",
    }


@app.delete("/v1/me/history")
async def erase_my_history(req: Request, p: Principal = Depends(auth.recent_member)) -> dict[str, Any]:
    """Right to erasure (DPDP Act 2023 s.12) for conversation data, across every registered store.
    Orders, claims and medical records stay (legal retention), and emergency tickets stay with ops."""
    agent = _agent(req)
    outcome = await erase_user(ErasureContext(p.sub, agent), attempts=agent.deps.settings.erasure_attempts)
    counts = {row["store"]: row["count"] for row in outcome["stores"]}
    return {
        "threads_erased": counts.get("conversation_checkpoints", 0),
        "traces_erased": counts.get("traces_and_feedback", 0),
        **outcome,
        "backup_erasure_window_days": agent.deps.settings.backup_retention_days,
    }


# ------------------------------------------------------------------------------- ops
