"""Typed contracts between graph nodes. Enums + bounds make a bad model output a
validation error (caught, repaired, traced) instead of a silent downstream bug."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .verify import CITE

_REF = r"(?:[a-z_][a-z0-9_-]*#[a-z0-9-]+|tool:[a-z_]+)"
# "[[tool:x]]", "[tool:x, doc#part]" and "[tool:x], [doc#part]": the ways a model writes sources other than "[tool:x]"
_CITE_GROUP = re.compile(rf"\[[\[ ]*{_REF}(?:[ ,;\[\]]+{_REF})*[ \]]*\]")

Intent = Literal[
    "order_status", "refund_cancel", "lab_booking", "consult_booking", "claim_status",
    "vaccination_journey", "surgery_journey", "health_records", "policy_faq", "medical_advice", "human_agent", "chitchat",
]


class Entities(BaseModel):
    order_id: str | None = Field(None, pattern=r"^ORD-\d{4,8}$")
    claim_id: str | None = Field(None, pattern=r"^CLM-\d{4,8}$")
    booking_id: str | None = Field(None, pattern=r"^(LAB|BKG)-\d{4,8}$")
    slot_id: str | None = Field(None, pattern=r"^S-\d{1,5}$")
    city: str | None = None
    specialty: str | None = None
    procedure: str | None = None
    child_name: str | None = None
    pincode: str | None = None
    member: str | None = Field(None, description="whose records: 'self', a relation (father, mother) or a family member's first name")
    medicine: str | None = Field(None, description="a medicine brand or molecule exactly as written, e.g. 'Brufen', 'Combiflam'")
    analyte: str | None = Field(None, description="a lab test: hba1c, ldl, fasting_glucose, vitamin_d, creatinine, tsh")

    @field_validator("order_id", "claim_id", "booking_id", "slot_id", mode="before")
    @classmethod
    def _norm_id(cls, v: object) -> object:
        # models write "ord1043", "Ord-1043", "ORD 1043"; normalise before the pattern check
        # instead of burning a repair round-trip on a cosmetic difference
        if isinstance(v, str) and (m := re.fullmatch(r"\s*([A-Za-z]+)[\s-]?(\d+)\s*", v)):
            return f"{m.group(1).upper()}-{m.group(2)}"
        return v


class IntentResult(BaseModel):
    intent: Intent
    confidence: float = Field(ge=0, le=1)
    entities: Entities = Field(default_factory=Entities)
    needs_retrieval: bool = True
    needs_live_data: bool = Field(True, description="True if the answer depends on personal records, current appointment availability, the current cashless hospital network, or an action. False for general policy questions.")
    search_query: str = Field(min_length=1, max_length=400)


class AnswerOut(BaseModel):
    answer: str = Field(min_length=1, max_length=1500)
    citations: list[str] = Field(default_factory=list, max_length=12)
    abstained: bool = False
    follow_up: str | None = None

    @field_validator("answer")
    @classmethod
    def _plain_citations(cls, text: str) -> str:
        """One bracket pair per source, so the screens and WhatsApp can remove or label every one."""
        return _CITE_GROUP.sub(lambda group: "".join(f"[{ref}]" for ref in re.findall(_REF, group[0])), text)

    @field_validator("citations")
    @classmethod
    def _bare_refs(cls, refs: list[str]) -> list[str]:
        return [match[1] if (match := CITE.fullmatch(ref.strip())) else ref for ref in refs]


class SmallTalkOut(BaseModel):
    answer: str = Field(min_length=1, max_length=750)
    abstained: bool = Field(description="True when declining an out-of-scope or unsupported request. False for greetings or answers about Sahay.")
