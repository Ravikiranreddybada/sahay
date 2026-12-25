"""The documents of a live client. Staff add a draft; an owner or an admin reads and approves it."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from ..auth import Principal
from ..tenancy.documents import MAX_BODY, ClientDocuments, DocumentError
from ._handlers import _limit
from .people_routes import live_admin, live_staff

router = APIRouter(prefix="/v1/org/documents")


class DocumentIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    body: str = Field(min_length=20, max_length=MAX_BODY)
    review_by: date

    @field_validator("title")
    @classmethod
    def _one_line(cls, value: str) -> str:
        return " ".join(value.split())

    @field_validator("review_by")
    @classmethod
    def _soon(cls, value: date) -> date:
        if not date.today() < value <= date.today() + timedelta(days=3 * 366):
            raise ValueError("choose a day in the next three years")
        return value


def _documents(req: Request) -> ClientDocuments:
    return req.app.state.agent.deps.documents


@router.get("")
async def list_documents(req: Request, p: Principal = Depends(live_staff)) -> dict[str, Any]:
    return {"documents": await _documents(req).everything(p.org), "can_approve": p.role in {"owner", "admin"}}


@router.post("", status_code=201)
async def add_document(body: DocumentIn, req: Request, p: Principal = Depends(live_staff)) -> dict[str, str]:
    await _limit(req, p.sub)
    try:
        doc_id = await _documents(req).add(p.org, p.sub, title=body.title, body=body.body, review_by=body.review_by)
    except DocumentError as exc:
        raise HTTPException(409, str(exc)) from None
    return {"doc_id": doc_id, "status": "draft"}


@router.post("/{doc_id}/approve")
async def approve_document(doc_id: str, req: Request, p: Principal = Depends(live_admin)) -> dict[str, str]:
    await _limit(req, p.sub)
    try:
        found = await _documents(req).approve(p.org, p.sub, doc_id)
    except DocumentError as exc:
        raise HTTPException(503, str(exc)) from None
    if not found:
        raise HTTPException(404, "No such document.")
    return {"doc_id": doc_id, "status": "approved"}


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, req: Request, p: Principal = Depends(live_admin)) -> dict[str, bool]:
    if not await _documents(req).remove(p.org, p.sub, doc_id):
        raise HTTPException(404, "No such document.")
    return {"removed": True}
