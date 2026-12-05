"""Consent, disclaimer and WhatsApp-ownership routes.

The account holder's routes take the identity from the session. A family member has no
account, so their revocation routes are public, rate limited per address, and prove
themselves with a code sent to the phone on record.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ... import auth
from ...auth import Principal
from ...store.consent_grants import ConsentFlowError, ConsentGrants
from ..client_ip import public_rate_limit

router = APIRouter()

ID = r"^[A-Za-z0-9-]{1,64}$"


class DisclaimerIn(BaseModel):
    version: str = Field(max_length=64)


class ConsentRequestIn(BaseModel):
    member_id: str = Field(pattern=ID)
    scopes: list[str] = Field(min_length=1, max_length=3)
    duration_days: int = Field(180, ge=1, le=365)


class CodeIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class ReceiptIn(BaseModel):
    receipt_id: str = Field(pattern=ID)


class ContactIn(BaseModel):
    phone: str = Field(pattern=r"^\d{10,15}$")


async def _limit_member(req: Request, user_id: str) -> None:
    allowed, retry = await req.app.state.limiter.acquire(user_id)
    if not allowed:
        raise HTTPException(429, "Too many requests. Please wait a moment.",
                            headers={"Retry-After": str(int(retry) + 1)})


async def _flow(call: Any) -> Any:
    try:
        return await call
    except ConsentFlowError as exc:
        raise HTTPException(exc.status, exc.message) from exc


def _grants(req: Request) -> ConsentGrants:
    return req.app.state.agent.consent_grants


# ------------------------------------------------------------------ the account holder's disclaimer
@router.get("/v1/me/disclaimer")
async def disclaimer_status(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    return await req.app.state.agent.consent_gate.status(p.sub)


@router.post("/v1/me/disclaimer")
async def accept_disclaimer(body: DisclaimerIn, req: Request, p: Principal = Depends(auth.member)) -> dict[str, bool]:
    if not await req.app.state.agent.consent_gate.accept(p.sub, body.version):
        raise HTTPException(409, "The notice has changed. Please read it again.")
    return {"accepted": True}


# ------------------------------------------------------------------ family consent, account holder
@router.get("/v1/consents")
async def list_consents(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    return await _grants(req).list_for(p.sub)


@router.post("/v1/consents/requests")
async def request_consent(body: ConsentRequestIn, req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    await _limit_member(req, p.sub)
    return await _flow(_grants(req).request_grant(p.sub, body.member_id, body.scopes, body.duration_days))


@router.post("/v1/consents/requests/{request_id}/verify")
async def verify_consent(request_id: str, body: CodeIn, req: Request,
                         p: Principal = Depends(auth.member)) -> dict[str, Any]:
    await _limit_member(req, p.sub)
    return await _flow(_grants(req).verify_grant(p.sub, request_id, body.code))


@router.post("/v1/consents/{consent_id}/revoke")
async def revoke_consent(consent_id: str, req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    return await _flow(_grants(req).revoke_as_holder(p.sub, consent_id))


# ------------------------------------------------------------------ family consent, the member (no account)
@router.post("/v1/consent-revocations", dependencies=[Depends(public_rate_limit)])
async def request_member_revocation(body: ReceiptIn, req: Request) -> dict[str, Any]:
    return await _flow(_grants(req).request_member_revocation(body.receipt_id))


@router.post("/v1/consent-revocations/{request_id}/verify", dependencies=[Depends(public_rate_limit)])
async def verify_member_revocation(request_id: str, body: CodeIn, req: Request) -> dict[str, Any]:
    return await _flow(_grants(req).verify_member_revocation(request_id, body.code))


@router.post("/v1/ops/members/{member_id}/contact")
async def register_member_contact(member_id: str, body: ContactIn, req: Request,
                                  p: Principal = Depends(auth.ops)) -> dict[str, str]:
    await _flow(_grants(req).register_contact(member_id, body.phone, p.sub))
    return {"member_id": member_id, "status": "registered"}


# ------------------------------------------------------------------ WhatsApp ownership
@router.post("/v1/me/whatsapp/link-code")
async def whatsapp_link_code(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    await _limit_member(req, p.sub)
    return await req.app.state.agent.whatsapp_ownership.start_link(p.sub)


@router.get("/v1/me/whatsapp")
async def whatsapp_links(req: Request, p: Principal = Depends(auth.member)) -> dict[str, Any]:
    phones = await req.app.state.agent.whatsapp_ownership.phones_of(p.sub)
    return {"numbers": [f"******{phone[-4:]}" for phone in phones]}


@router.delete("/v1/me/whatsapp")
async def whatsapp_unlink(req: Request, p: Principal = Depends(auth.member)) -> dict[str, int]:
    return {"unlinked": await req.app.state.agent.whatsapp_ownership.unlink_user(p.sub)}
