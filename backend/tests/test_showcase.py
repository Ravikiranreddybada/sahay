"""The showcase starts with its made-up hospital, and each step that its start page promises works.

It runs in its own process: the stand-ins replace parts of the product, and must not reach the other tests.
"""

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet

BACKEND = Path(__file__).resolve().parents[1]
WEB = "http://127.0.0.1:3999"


def _env(port, data, **more):
    key = lambda: Fernet.generate_key().decode()  # noqa: E731
    empty = ("SAHAY_DATABASE_URL", "SAHAY_REDIS_URL", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "SAHAY_MCP_PUBLIC_URL", "SAHAY_NEON_AUTH_URL")
    return {**os.environ, **dict.fromkeys(empty, ""), "SAHAY_ENV": "dev", "SAHAY_DEV_LOGIN": "true", "SAHAY_PLATFORM_LIVE": "true",
            "SAHAY_LLM_PROVIDER": "offline", "SAHAY_DATA_DIR": str(data), "SAHAY_REMINDER_INTERVAL_S": "0", "SAHAY_RATE_LIMIT_PER_MIN": "600",
            "SAHAY_IP_RATE_LIMIT_PER_MIN": "1200", "SAHAY_EMAIL_API_KEY": "stand-in", "SAHAY_EMAIL_FROM": "Sahay <no-reply@sahay.test>",
            "SAHAY_AUTH_SECRET": key(), "SAHAY_CONNECTION_KEYS": key(), "SAHAY_OUTBOX_ENCRYPTION_KEY": key(),
            "SAHAY_WEB_PUBLIC_URL": WEB, "SHOWCASE_API_URL": f"http://127.0.0.1:{port}", **more}


@pytest.fixture(scope="module")
def http(tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    data = tmp_path_factory.mktemp("showcase")
    with (data / "log").open("w") as log:
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "loadtest.showcase_app:app", "--port", str(port)],
                                  cwd=BACKEND, env=_env(port, data), stdout=log, stderr=log)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30) as client:
            for _ in range(240):
                assert server.poll() is None, (data / "log").read_text()[-3000:]
                try:
                    client.get("/healthz")
                    break
                except httpx.ConnectError:
                    time.sleep(0.25)
            yield client
    finally:
        server.terminate()
        server.wait(10)


def who(http, email):
    return {"Authorization": f"Bearer {http.post('/v1/auth/dev-staff', json={'email': email}).json()['token']}"}


def post(http, path, headers, body=None):
    answer = http.post(f"/v1{path}", headers=headers, json=body or {})
    assert answer.is_success, (path, answer.status_code, answer.text)
    return answer.json()


def arrives(http, name, match):
    for _ in range(60):
        rows = http.get("/showcase/state").json()[name]
        if found := [r for r in rows if match(r)]:
            return found
        time.sleep(0.25)
    raise AssertionError((name, rows))


def test_it_starts_filled_and_says_that_the_data_is_made_up(http):
    for page in ("/showcase", "/showcase/world", "/showcase/website"):
        assert "made-up data" in http.get(page).text
    owner = who(http, "owner@city.test")
    connections = http.get("/v1/org/connections", headers=owner).json()["connections"]
    assert {c["provider"] for c in connections if c["enabled"]} == {"fhir", "drugbank", "gemini", "slack", "gmail", "calendar"}
    assert arrives(http, "mails", lambda m: m["to"] == "suresh@home.test")


def test_the_patient_reads_the_hospital_record_and_a_refill_reaches_the_webhook_and_the_nurse(http):
    patient = who(http, "suresh@home.test")
    said = post(http, "/chat", patient, {"message": "What medicines am I taking?", "thread_id": "t1"})
    assert "Warfarin" in str(said) and not said.get("degraded")
    before = len(http.get("/showcase/state").json()["hooks"])
    post(http, "/chat", patient, {"message": "Please refill Lipitor 10 mg", "thread_id": "t2"})
    done = post(http, "/chat/confirm", patient, {"thread_id": "t2", "approved": True})
    assert "is recorded" in done["answer"], done
    arrives(http, "hooks", lambda h: "refill.requested" in h["body"])
    for _ in range(60):
        hooks = http.get("/showcase/state").json()["hooks"]
        if len(hooks) > before:
            break
        time.sleep(0.25)
    assert len(hooks) > before and all(h["signature"] for h in hooks)
    assert arrives(http, "mails", lambda m: m["to"] == "nurse@city.test" and "waits in Sahay" in m["subject"])


def test_an_invited_person_joins_once_and_a_second_webhook_is_signed_correctly(http):
    owner = who(http, "owner@city.test")
    post(http, "/org/people/invitations", owner, {"email": "new@city.test", "name": "New Person", "role": "staff", "send": True})
    letter = arrives(http, "mails", lambda m: m["to"] == "new@city.test")[0]["text"]
    token = re.search(r"/join\S*?([\w-]{20,})", letter)[1]
    post(http, "/join", who(http, "new@city.test"), {"token": token})
    assert http.post("/v1/join", headers=who(http, "new@city.test"), json={"token": token}).status_code == 404
    hook = post(http, "/org/webhooks", owner, {"url": "https://hooks.city.test/second"})
    post(http, f"/org/webhooks/{hook['hook_id']}/test", owner)
    assert all(h["signature"] for h in arrives(http, "hooks", lambda h: "test" in h["body"]))


def test_an_emergency_gets_the_fixed_answer(http):
    assert "112" in str(post(http, "/chat", who(http, "suresh@home.test"), {"message": "I have severe chest pain", "thread_id": "t3"}))


def test_the_nurse_signs_in_to_slack_then_asks_and_sends_only_after_a_yes(http):
    nurse = who(http, "nurse@city.test")
    slack = next(a for a in http.get("/v1/org/apps", headers=nurse).json()["apps"] if a["name"] == "Slack")
    assert not slack["signed_in"]
    page = http.get(post(http, f"/org/apps/{slack['id']}/sign-in", nurse)["url"])
    assert "Stand-in for the Slack sign-in" in page.text
    link = re.search(r'class="go" href="([^"]+)"', page.text)[1].replace("&amp;", "&")
    back = parse_qs(urlparse(http.get(link).headers["location"]).query)
    post(http, "/org/apps/finish", nurse, {"code": back["code"][0], "state": back["state"][0]})
    ask = lambda text: post(http, "/org/apps/ask", nurse, {"message": text})  # noqa: E731
    assert "Ward 3 is full" in ask("Is ward 3 full?")["answer"]
    assert "4 pm" in ask("What does the mail say about the delivery?")["answer"]
    assert "Ward round" in ask("What is in my calendar today?")["answer"]
    for text, app in (("Tell the ward on Slack that two beds are ready", "Slack"),
                      ("Write to ravi@supplies.test that 4 pm is fine", "Gmail"), ("Add an event: Bed meeting", "Google Calendar")):
        waiting = ask(text)["action"]
        sent = lambda name=app: [r for r in http.get("/showcase/state").json()["sent"] if r["app"] == name]  # noqa: E731
        assert waiting and not sent()
        assert post(http, f"/org/apps/actions/{waiting['id']}", nurse, {"approve": True})["status"] == "done"
        assert len(sent()) == 1


def test_staff_add_a_patient_and_make_a_report_with_the_interaction(http):
    owner = who(http, "owner@city.test")
    found = post(http, "/org/patients/find", owner, {"number": "MRN-1002"})["matches"][0]
    assert found["name"] == "Meera Nair"
    post(http, "/org/patients", owner, {"record_ref": found["record_ref"], "confirm": True})
    suresh = next(p for p in http.get("/v1/org/patients", headers=owner).json()["patients"] if p["name"] == "Suresh Iyer")
    report = str(post(http, "/org/reports/build", owner, {"patient": suresh.get("patient_id") or suresh["id"]})).casefold()
    assert "bleeding" in report and "made-up" in report


def test_the_website_chat_and_the_schedules_work(http):
    key = re.search(r'data-key="([^"]+)"', http.get("/showcase/website").text)[1]
    said = http.post(f"/v1/widget/{key}/ask", json={"message": "What are the visiting hours?"}).json()
    assert "16:00" in said["answer"], said
    assert http.post("/showcase/run-schedules").json() == {"done": True}
    assert arrives(http, "mails", lambda m: "Sahay report" in m["subject"])


def test_it_refuses_a_real_service(tmp_path):
    run = subprocess.run([sys.executable, "-c", "import loadtest.showcase_app"], cwd=BACKEND, env=_env(8999, tmp_path, SAHAY_WHATSAPP_ACCESS_TOKEN="x"),
                         capture_output=True, text=True, timeout=60)
    assert run.returncode != 0 and "must reach no real service" in run.stderr


@pytest.mark.parametrize("wrong", [{"SAHAY_ENV": "demo"}, {"SHOWCASE_API_URL": "https://sahay.example.com"}, {"SAHAY_DATABASE_URL": "postgresql://x/y"}])
def test_it_refuses_to_start_anywhere_but_on_this_computer(tmp_path, wrong):
    run = subprocess.run([sys.executable, "-c", "import loadtest.showcase_app"], cwd=BACKEND, env=_env(8999, tmp_path, **wrong),
                         capture_output=True, text=True, timeout=60)
    assert run.returncode != 0 and "The showcase runs only on this computer" in run.stderr
