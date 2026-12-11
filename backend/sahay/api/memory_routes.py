"""View, add and delete what Sahay remembers about the signed-in person."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import auth
from ..agent import memory_notes
from ..auth import Principal
from ..safety.injection import injection_score
from ..safety.pii import redact
from ..safety.triage import triage

router = APIRouter(prefix="/v1/me/memory")


class NoteIn(BaseModel):
    text: str = Field(min_length=3, max_length=memory_notes.MAX_CHARS)


@router.get("")
async def list_notes(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    return {"notes": await memory_notes.list_for(req.app.state.agent.deps.sql, p.sub), "limit": memory_notes.LIMIT}


@router.post("")
async def add_note(req: Request, body: NoteIn, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    text = " ".join(body.text.split())
    if triage(text).emergency:
        raise HTTPException(422, "This sounds urgent. Call 112 or your nearest emergency service now. It was not saved.")
    if injection_score(text)[0] >= 0.5:
        raise HTTPException(422, "A note cannot give the assistant instructions about its rules. Write a preference or a fact about you.")
    note_id = await memory_notes.add(req.app.state.agent.deps.sql, p.sub, redact(text).text)
    if note_id is None:
        raise HTTPException(409, f"You can keep {memory_notes.LIMIT} notes. Delete one first.")
    return {"id": note_id}


@router.delete("/{note_id}")
async def delete_note(req: Request, note_id: str, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    if not await memory_notes.delete(req.app.state.agent.deps.sql, p.sub, note_id):
        raise HTTPException(404, "No such note.")
    return {"deleted": True}
