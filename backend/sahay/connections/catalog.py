"""The fixed list of services a client can connect, with the true state of each one.

A client picks from this list. It cannot add a service of its own, because every entry needs code that knows
how to read it and a test that proves it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

Kind = Literal["ai", "records", "medicines", "network"]
SignIn = Literal["api_key", "signed_token", "approval"]
State = Literal["ready", "blocked"]


@dataclass(frozen=True)
class Provider:
    id: str
    kind: Kind
    name: str
    what: str
    sign_in: SignIn
    state: State
    note: str = ""
    key_optional: bool = False
    models: tuple[str, ...] = ()  # each one has a price in llm/models.yaml; the first is the default


@dataclass(frozen=True)
class Group:
    kind: Kind
    title: str
    what: str
    demo: str  # what the public demo uses in its place


GROUPS: tuple[Group, ...] = (
    Group("ai", "AI model", "Writes the answers from the facts that Sahay finds.", "Sahay's own demo model"),
    Group("records", "Hospital records", "Appointments, medicines and lab results.", "Synthetic patient records"),
    Group("medicines", "Medicine data", "What a medicine contains and which interactions are recorded.", "A small built-in list"),
    Group("network", "India health network", "Record exchange with the patient's consent.", "Not used in the demo"),
)

PROVIDERS: dict[str, Provider] = {p.id: p for p in (
    Provider("gemini", "ai", "Google Gemini", "Gemini models with your own Google key.", "api_key", "ready",
             models=("gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro")),
    Provider("anthropic", "ai", "Anthropic Claude", "Claude models with your own Anthropic key.", "api_key", "ready",
             models=("claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6")),
    Provider("fhir", "records", "Hospital record system (FHIR R4)", "Reads records from your FHIR server. It never writes.",
             "signed_token", "ready", "Your hospital must register Sahay first."),
    Provider("openfda", "medicines", "openFDA", "US medicine labels: ingredients and warnings.", "api_key", "ready",
             "US data. It does not check interactions between two medicines.", key_optional=True),
    Provider("drugbank", "medicines", "DrugBank Clinical API", "Recorded interactions between medicines.", "api_key", "ready",
             "Needs your own DrugBank licence."),
    Provider("abdm", "network", "ABDM", "Consent and record exchange in India.", "approval", "blocked",
             "Not built. It needs an approved ABDM sandbox account."),
)}


def catalogue() -> list[dict[str, Any]]:
    return [{"id": g.kind, "title": g.title, "what": g.what, "demo": g.demo,
             "options": [{"id": p.id, "name": p.name, "what": p.what, "sign_in": p.sign_in, "state": p.state, "note": p.note,
                          "key_optional": p.key_optional, "models": list(p.models)} for p in PROVIDERS.values() if p.kind == g.kind]} for g in GROUPS]
