"""The fixed list of services a client can connect, with the true state of each one.

A client picks from this list. It cannot add a service of its own, because every entry needs code that knows
how to read it and a test that proves it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

Kind = Literal["ai", "records", "medicines", "slack", "gmail", "calendar", "network"]
SignIn = Literal["api_key", "signed_token", "staff_sign_in", "approval"]
State = Literal["ready", "blocked"]


@dataclass(frozen=True)
class Field:
    id: str
    label: str
    hint: str = ""
    choices: tuple[tuple[str, str], ...] = ()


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
    fields: tuple[Field, ...] = ()  # what the owner types beside the key
    secret_name: str = "Key"
    models: tuple[str, ...] = ()  # each one has a price in llm/models.yaml; the first is the default


@dataclass(frozen=True)
class Group:
    kind: Kind
    title: str
    what: str
    demo: str  # what the public demo uses in its place


ONLY_LIVE = "Works in a client's own workspace only"

GROUPS: tuple[Group, ...] = (
    Group("ai", "AI model", "Writes the answers from the facts that Sahay finds.", "Sahay's own demo model"),
    Group("records", "Hospital records", "Appointments, medicines and lab results.", "Synthetic patient records"),
    Group("medicines", "Medicine data", "What a medicine contains and which interactions are recorded.", "A small built-in list"),
    Group("slack", "Slack", "Staff search channels and prepare messages.", ONLY_LIVE),
    Group("gmail", "Gmail", "Staff search their own mail and prepare e-mails.", ONLY_LIVE),
    Group("calendar", "Google Calendar", "Staff see their own calendar and prepare events.", ONLY_LIVE),
    Group("network", "India health network", "Record exchange with the patient's consent.", "Not used in the demo"),
)

APP_FIELDS = (Field("client_id", "Client ID", "From the OAuth app of your organisation"),
              Field("access", "What staff may do", choices=(("read", "Read only"), ("write", "Read, and send after a yes"))))

PROVIDERS: dict[str, Provider] = {p.id: p for p in (
    Provider("gemini", "ai", "Google Gemini", "Gemini models with your own Google key.", "api_key", "ready",
             models=("gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro")),
    Provider("anthropic", "ai", "Anthropic Claude", "Claude models with your own Anthropic key.", "api_key", "ready",
             models=("claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6")),
    Provider("fhir", "records", "Hospital record system (FHIR R4)", "Reads records from your FHIR server. It never writes.",
             "signed_token", "ready", "Your hospital must register Sahay first.", secret_name="Private key (PEM)", fields=(
                 Field("base_url", "FHIR address", "https://fhir.example.org/r4"),
                 Field("token_url", "Token address", "https://auth.example.org/token"),
                 Field("client_id", "Client ID", "From the registration at your hospital"),
                 Field("key_id", "Key ID", "The kid of the public key that you registered"),
                 Field("scopes", "Permission style", choices=(("v2", "SMART v2 (.rs)"), ("v1", "SMART v1 (.read)"))))),
    Provider("openfda", "medicines", "openFDA", "US medicine labels: ingredients and warnings.", "api_key", "ready",
             "US data. It does not check interactions between two medicines.", key_optional=True),
    Provider("drugbank", "medicines", "DrugBank Clinical API", "Recorded interactions between medicines.", "api_key", "ready",
             "Needs your own DrugBank licence.", fields=(
                 Field("region", "Region of the product names", choices=(
                     ("us", "United States"), ("ca", "Canada"), ("eu", "European Union"), ("it", "Italy"), ("at", "Austria"), ("tr", "Turkey"),
                     ("co", "Colombia"), ("my", "Malaysia"), ("sg", "Singapore"), ("th", "Thailand"), ("idn", "Indonesia"))),)),
    Provider("slack", "slack", "Slack", "Each staff member signs in with their own Slack account.", "staff_sign_in", "ready",
             "Needs an internal Slack app of your workspace, with MCP switched on.", secret_name="Client secret", fields=APP_FIELDS),
    Provider("gmail", "gmail", "Gmail", "Each staff member signs in with their own Google account.", "staff_sign_in", "ready",
             "Needs a Google Cloud project with the Gmail MCP service and a web OAuth client.", secret_name="Client secret", fields=APP_FIELDS),
    Provider("calendar", "calendar", "Google Calendar", "Each staff member signs in with their own Google account.", "staff_sign_in", "ready",
             "Needs a Google Cloud project with the Calendar MCP service and a web OAuth client.", secret_name="Client secret", fields=APP_FIELDS),
    Provider("abdm", "network", "ABDM", "Consent and record exchange in India.", "approval", "blocked",
             "Not built. It needs an approved ABDM sandbox account."),
)}


def catalogue() -> list[dict[str, Any]]:
    return [{"id": g.kind, "title": g.title, "what": g.what, "demo": g.demo,
             "options": [{"id": p.id, "name": p.name, "what": p.what, "sign_in": p.sign_in, "state": p.state, "note": p.note,
                          "key_optional": p.key_optional, "models": list(p.models), "secret_name": p.secret_name,
                          "fields": [{"id": f.id, "label": f.label, "hint": f.hint, "choices": [{"id": i, "name": n} for i, n in f.choices]}
                                     for f in p.fields]} for p in PROVIDERS.values() if p.kind == g.kind]} for g in GROUPS]
