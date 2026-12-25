"""Fills the showcase through the same API that a real hospital uses. So each step here also proves the feature works."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

from sahay.config import Settings
from sahay.tenancy import create_org
from tests.fhir_server import CONFIG, PEM

OWNER, NURSE, PATIENT = "owner@city.test", "nurse@city.test", "suresh@home.test"
APP_CLIENT, APP_SECRET = "client-1", "app-secret-value-0001"  # the stand-in sign-in service knows only this pair

DOCUMENTS = (
    ("Visiting hours", "# Visiting hours\n\nVisitors are welcome each day from 16:00 to 18:30. Two visitors at a time."),
    ("Fasting blood test", "# Fasting blood test\n\nDo not eat for 10 to 12 hours before the test. You can drink plain water."),
    ("Parking", "# Parking\n\nPatients can park in Block C. The first two hours are free."),
)
QUESTIONS = ("What medicines am I taking?", "When is my next appointment?", "What are the visiting hours?")


class Seeder:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def call(self, method: str, path: str, who: dict[str, str], body: Any = None) -> Any:
        answer = await self.http.request(method, f"/v1{path}", headers=who, json=body)
        if answer.is_error:
            raise RuntimeError(f"the showcase could not do {method} {path}: {answer.status_code} {answer.text[:300]}")
        return answer.json()

    async def post(self, path: str, who: dict[str, str], body: Any = None) -> Any:
        return await self.call("POST", path, who, {} if body is None else body)

    async def join(self, email: str, token: str) -> dict[str, str]:
        session = await self.post("/auth/dev-staff", {}, {"email": email})
        who = {"Authorization": f"Bearer {session['token']}"}
        await self.post("/join", who, {"token": token})
        return who

    async def connect(self, owner: dict[str, str], provider: str, secret: str, **config: str) -> str:
        made = await self.post("/org/connections", owner, {"provider": provider, "secret": secret, "config": config})
        await self.post(f"/org/connections/{made['id']}/on", owner)
        return str(made["id"])


async def seed(app: Any, world: Any, settings: Settings) -> dict[str, str]:
    """Returns the key of the website chat."""
    args = argparse.Namespace(name="City Hospital", kind="hospital", city="Pune", owner_email=OWNER, owner_name="Dr Anita Rao")
    _, token = await create_org.create(app.state.agent.deps.sql, args, settings.invite_ttl_s)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1", timeout=60) as http:
        do = Seeder(http)
        owner = await do.join(OWNER, token)
        await _set_up(do, owner)
        apps = await _connect(do, owner)
        hook = await do.post("/org/webhooks", owner, {"url": "https://hooks.city.test/sahay"})
        world.hook_secret = hook["secret"]
        nurse = await _nurse(do, owner, apps)
        await _patient(do, nurse)
        await do.post("/org/work-reports", owner, {"every": "week"})
        await do.post("/org/work-reports/schedules", owner, {"every": "week"})
        widget = await do.post("/org/widget", owner, {"origins": ["https://www.city.test"], "enabled": True})
    return {"widget": widget["widget"]["key"]}


async def _set_up(do: Seeder, owner: dict[str, str]) -> None:
    await do.post("/org/settings", owner, {"accent": "blue", "greeting": "Welcome to City Hospital. How can I help you?"})
    await do.post("/org/reports/letterhead", owner, {
        "address": "1 Test Road, Pune", "phone": "020 0000 0000", "signatory": "Dr Anita Rao", "signatory_title": "Medical Director",
        "footer": "Showcase. Made-up hospital and made-up patient."})
    review = (date.today() + timedelta(days=180)).isoformat()
    for title, body in DOCUMENTS:
        made = await do.post("/org/documents", owner, {"title": title, "body": body, "review_by": review})
        await do.post(f"/org/documents/{made['doc_id']}/approve", owner)


async def _connect(do: Seeder, owner: dict[str, str]) -> dict[str, str]:
    await do.connect(owner, "fhir", PEM, **CONFIG)
    await do.connect(owner, "drugbank", "made-up-key", region="us")
    await do.connect(owner, "gemini", "made-up-gemini-key-0001")
    return {name: await do.connect(owner, name, APP_SECRET, client_id=APP_CLIENT, access="write") for name in ("slack", "gmail", "calendar")}


async def _nurse(do: Seeder, owner: dict[str, str], apps: dict[str, str]) -> dict[str, str]:
    """Gmail and Calendar are signed in. Slack is left, so the sign-in itself can be shown."""
    made = await do.post("/org/people/invitations", owner, {"email": NURSE, "name": "Nurse Rao", "role": "staff", "send": True})
    nurse = await do.join(NURSE, made["token"])
    await do.post("/org/alerts", nurse, {"level": "all"})
    for name in ("gmail", "calendar"):
        url = (await do.post(f"/org/apps/{apps[name]}/sign-in", nurse))["url"]
        await do.post("/org/apps/finish", nurse, {"code": "made-up-code", "state": parse_qs(urlparse(url).query)["state"][0]})
    await do.post("/org/apps/schedules", nurse, {"question": "Which meetings are in my calendar today?", "every": "day"})
    return nurse


async def _patient(do: Seeder, nurse: dict[str, str]) -> None:
    found = (await do.post("/org/patients/find", nurse, {"number": "MRN-1001"}))["matches"][0]
    linked = await do.post("/org/patients", nurse, {"record_ref": found["record_ref"], "confirm": True})
    invited = await do.post(f"/org/patients/{linked['patient_id']}/invitation", nurse, {"email": PATIENT, "send": True})
    patient = await do.join(PATIENT, invited["token"])
    notice = await do.call("GET", "/me/disclaimer", patient)
    await do.post("/me/disclaimer", patient, {"version": notice["version"]})
    for i, question in enumerate(QUESTIONS):
        await do.post("/chat", patient, {"message": question, "thread_id": f"showcase-{i}"})
    await do.post("/chat", patient, {"message": "Please refill Warfarin 5 mg", "thread_id": "showcase-refill"})
    await do.post("/chat/confirm", patient, {"thread_id": "showcase-refill", "approved": True})
