"""Phase E access and privacy: ops key, read-only viewer, per-visitor sandbox, logout,
account deletion, sandbox expiry and the daily model-call cap."""

from __future__ import annotations

import re
import tempfile

import pytest
from fastapi.testclient import TestClient

from sahay.config import get_settings
from sahay.main import check_settings
from sahay.store.sandbox import read_visitor, sandbox_id, sign_visitor

KEY = "k" * 32


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("SAHAY_DATA_DIR", tempfile.mkdtemp(prefix="sahay-access-"))
    mp.setenv("SAHAY_REMINDER_INTERVAL_S", "0")
    mp.setenv("SAHAY_DEMO_SANDBOX", "true")
    mp.setenv("SAHAY_OPS_KEY", KEY)
    mp.setenv("SAHAY_RATE_LIMIT_PER_MIN", "1000")
    mp.setenv("SAHAY_IP_RATE_LIMIT_PER_MIN", "1000")
    get_settings.cache_clear()
    from sahay.main import app

    with TestClient(app) as c:
        yield c
    mp.undo()
    get_settings.cache_clear()


def login(client, persona, visitor=None, headers=None):
    r = client.post("/v1/auth/dev-login", json={"persona": persona, "visitor": visitor}, headers=headers or {})
    assert r.status_code == 200, r.text
    body = r.json()
    return body, {"Authorization": f"Bearer {body['token']}"}


def ask(client, headers, message, thread="t1"):
    r = client.post("/v1/chat", headers=headers, json={"message": message, "thread_id": thread})
    assert r.status_code == 200, r.text
    return r.json()


def confirm(client, headers, thread="t1"):
    r = client.post("/v1/chat/confirm", headers=headers, json={"approved": True, "thread_id": thread})
    assert r.status_code == 200, r.text
    return r.json()


def test_ops_without_the_key_is_a_read_only_viewer(client):
    body, viewer = login(client, "ops")
    assert body["role"] == "viewer"
    assert client.get("/v1/meta", headers=viewer).status_code == 200
    assert client.get("/metrics", headers=viewer).status_code == 403
    assert client.get("/v1/channels/outbox/dead", headers=viewer).status_code == 403
    assert client.post("/v1/kb/reindex", headers=viewer).status_code == 403
    assert client.post("/v1/handoffs/x/resolve", headers=viewer, json={}).status_code == 403
    assert client.post("/v1/chat", headers=viewer, json={"message": "hi"}).status_code == 403


def test_ops_key_must_match(client):
    assert client.post("/v1/auth/dev-login", json={"persona": "ops"}, headers={"X-Ops-Key": "wrong"}).status_code == 403
    body, ops = login(client, "ops", headers={"X-Ops-Key": KEY})
    assert body["role"] == "ops"
    assert client.get("/metrics", headers=ops).status_code == 200


def test_each_visitor_gets_a_private_copy(client):
    one, h1 = login(client, "U1001")
    two, h2 = login(client, "U1001")
    assert one["sub"] != two["sub"] and one["sub"].startswith("U1001-")
    again, _ = login(client, "U1001", one["visitor"])
    assert again["sub"] == one["sub"]

    assert ask(client, h1, "Cancel my order ORD-1043")["status"] == "needs_confirmation"
    confirm(client, h1)
    assert "cancel" in ask(client, h1, "Where is my order ORD-1043?", "t2")["answer"].lower()
    assert "packed" in ask(client, h2, "Where is my order ORD-1043?", "t2")["answer"].lower()


def test_sandbox_has_family_health_records_and_consent(client):
    _, h = login(client, "U1001")
    members = client.get("/v1/health/members", headers=h).json()["members"]
    assert {"Ananya", "Venkat"} <= {m["member"] for m in members}
    overview = client.get("/v1/health/overview?member=Venkat", headers=h).json()
    assert "error" not in overview["labs"] and "error" not in overview["medications"]
    _, expired = login(client, "U1003")
    assert "error" in client.get("/v1/health/overview?member=Shabana", headers=expired).json()["labs"]


def test_a_booked_slot_stays_free_for_other_visitors(client):
    _, h1 = login(client, "U1001")
    _, h2 = login(client, "U1001")
    shown = ask(client, h1, "Find me a dermatologist slot in Bangalore", "slot")["answer"]
    slot = re.search(r"S-\d{3}", shown).group(0)
    pending = ask(client, h1, f"Book slot {slot}", "slot")
    assert pending["status"] == "needs_confirmation"
    summary = pending["pending_action"]["summary"]
    assert re.search(r"Dr\. .+ on \d{4}-\d{2}-\d{2} \d{2}:\d{2} IST", summary)
    assert "for " in summary and "(account holder)" in summary
    confirm(client, h1, "slot")
    assert slot not in ask(client, h1, "Find me a dermatologist slot in Bangalore", "slot2")["answer"]
    assert slot in ask(client, h2, "Find me a dermatologist slot in Bangalore", "slot")["answer"]
    assert ask(client, h2, f"Book slot {slot}", "slot")["status"] == "needs_confirmation"
    booked = confirm(client, h2, "slot")["answer"]
    assert "BKG-" in booked


@pytest.mark.parametrize("search", [
    "Find me a dermatologist slot in Bengaluru",
    "I want to book a dermatologist in Bangalore",
])
def test_explicit_slot_search_and_booking_do_not_need_the_planner(client, monkeypatch, search):
    router = client.app.state.agent.deps.router
    generate = router.generate

    async def without_planner(**kwargs):
        assert kwargs["task"] not in {"classify", "plan_tools", "answer"}
        return await generate(**kwargs)

    monkeypatch.setattr(router, "generate", without_planner)
    _, headers = login(client, "U1001")
    options = ask(client, headers, search, "consult")
    slot = re.search(r"\bS-\d{3}\b", options["answer"]).group(0)
    assert options["grounded"] and options["status"] == "answered"
    prompt = ask(client, headers, f"Book slot {slot.lower()}", "consult")
    assert prompt["status"] == "needs_confirmation"
    assert prompt["pending_action"]["args"]["slot_id"] == slot
    assert "Dr. Kavya Iyer" in prompt["pending_action"]["summary"]
    assert "Ananya Rao (account holder)" in prompt["pending_action"]["summary"]
    assert slot in ask(client, headers, "Find me a dermatologist slot in Bengaluru", "another")["answer"]


def test_whatsapp_cancel_targets_the_current_order_and_requires_its_code(client, monkeypatch):
    router = client.app.state.agent.deps.router
    generate = router.generate

    async def without_planner(**kwargs):
        if kwargs.get("hints", {}).get("query") == "cancel ord1043":
            assert kwargs["task"] not in {"classify", "plan_tools", "answer"}
        return await generate(**kwargs)

    monkeypatch.setattr(router, "generate", without_planner)
    body, viewer = login(client, "ops")
    _, member = login(client, "U1001", body["visitor"])
    phone = client.get("/v1/channels/whatsapp/numbers", headers=viewer).json()[0]["phone"]

    def send(text):
        response = client.post("/v1/channels/whatsapp/simulate", headers=viewer, json={"phone": phone, "text": text})
        assert response.status_code == 200
        return response.json()["replies"][0]["body"]

    assert "ORD-1042" in send("Where is my order ORD-1042?")
    prompt = send("cancel ord1043")
    assert "Cancel order ORD-1043?" in prompt
    assert "packed" in ask(client, member, "Where is my order ORD-1043?")["answer"]
    retry = send("yes")
    assert "confirm again" in retry.lower()
    assert "packed" in ask(client, member, "Where is my order ORD-1043?")["answer"]
    code = re.search(r"reply YES (\d{6})", retry).group(1)
    assert "cancelled" in send(f"confirm_yes:{code}")
    assert "cancelled" in ask(client, member, "Where is my order ORD-1043?")["answer"]
    assert "out for delivery" in ask(client, member, "Where is my order ORD-1042?")["answer"]


def test_viewer_sees_only_their_own_traces(client):
    mine, h = login(client, "U1002")
    _, other = login(client, "U1002")
    own_trace = ask(client, h, "Where is my claim CLM-55012?", "v1")["trace_id"]
    other_trace = ask(client, other, "Where is my claim CLM-55012?", "v1")["trace_id"]
    _, viewer = login(client, "ops", mine["visitor"])
    seen = {row["trace_id"] for row in client.get("/v1/traces?limit=200", headers=viewer).json()}
    assert own_trace in seen and other_trace not in seen
    assert client.get(f"/v1/traces/{own_trace}", headers=viewer).status_code == 200
    assert client.get(f"/v1/traces/{other_trace}", headers=viewer).status_code == 404
    filtered = client.get(f"/v1/traces?user_id={sandbox_id('U1002', 'f' * 12)}", headers=viewer).json()
    assert {row["trace_id"] for row in filtered} <= seen


def test_a_demo_chat_opens_in_the_same_visitors_traces_only(client):
    def in_org(persona, visitor=None):
        r = client.post("/v1/auth/dev-login", json={"persona": persona, "visitor": visitor, "org": "sunrise"}).json()
        return r, {"Authorization": f"Bearer {r['token']}"}

    mine, member = in_org("U1001")
    trace = ask(client, member, "Find a cardiologist", "demo")["trace_id"]
    _, viewer = login(client, "ops", mine["visitor"])
    assert trace in {row["trace_id"] for row in client.get("/v1/traces?limit=100", headers=viewer).json()}
    assert client.get(f"/v1/traces/{trace}", headers=viewer).status_code == 200
    _, stranger = login(client, "ops")
    assert client.get(f"/v1/traces/{trace}", headers=stranger).status_code == 404


def test_a_member_sees_only_their_own_due_reminders(client):
    mine, member = login(client, "U1001")
    rows = client.get("/v1/me/reminders/due", headers=member)
    assert rows.status_code == 200 and {row["user_id"] for row in rows.json()} <= {mine["sub"]}
    assert client.get("/v1/me/reminders/due").status_code == 401


def test_viewer_handoffs_are_their_own(client):
    mine, h = login(client, "U1001")
    _, other = login(client, "U1001")
    ask(client, h, "I have chest pain", "e1")
    ask(client, other, "I have chest pain", "e1")
    _, viewer = login(client, "ops", mine["visitor"])
    rows = client.get("/v1/handoffs", headers=viewer).json()
    assert rows and {row["user_id"] for row in rows} == {mine["sub"]}


def test_viewer_whatsapp_is_limited_to_their_own_numbers(client):
    mine, viewer = login(client, "ops")
    _, other = login(client, "ops")
    numbers = client.get("/v1/channels/whatsapp/numbers", headers=viewer).json()
    theirs = client.get("/v1/channels/whatsapp/numbers", headers=other).json()
    assert len(numbers) == 4 and not {n["phone"] for n in numbers} & {n["phone"] for n in theirs}

    def send(phone, text, headers=viewer):
        return client.post("/v1/channels/whatsapp/simulate", headers=headers, json={"phone": phone, "text": text})

    reply = send(numbers[0]["phone"], "Where is my order ORD-1042?")
    assert reply.status_code == 200 and "ORD-1042" in reply.json()["replies"][0]["body"]
    assert send(theirs[0]["phone"], "hi").status_code == 403
    assert send("919800000001", "hi").status_code == 403
    box = client.get("/v1/channels/outbox", headers=viewer).json()
    assert box and all(row["user_id"].endswith(mine["visitor"].split(".")[0]) for row in box)
    assert client.get("/v1/channels/outbox", headers=other).json() == []
    due = client.get("/v1/reminders/due", headers=viewer).json()
    assert due and {row["user_id"] for row in due} == {f"U1003-{mine['visitor'].split('.')[0]}"}
    assert client.post("/v1/reminders/run", headers=viewer).json()["messages"] >= 1
    assert client.get("/v1/reminders/due", headers=other).json()


def test_viewer_links_the_spare_number_with_a_code_and_unlinks_it(client):
    seen, viewer = login(client, "ops")
    _, member = login(client, "U1001", visitor=seen["visitor"])
    spare = client.get("/v1/channels/whatsapp/numbers", headers=viewer).json()[-1]["phone"]

    def send(text):
        r = client.post("/v1/channels/whatsapp/simulate", headers=viewer, json={"phone": spare, "text": text})
        assert r.status_code == 200, r.text
        return r.json()["replies"][0]["body"]

    assert "isn't linked" in send("Where is my order ORD-1042?")
    assert any(row["recipient"] == spare for row in client.get("/v1/channels/outbox", headers=viewer).json())
    code = client.post("/v1/me/whatsapp/link-code", headers=member).json()["send"]
    assert "now linked" in send(code)
    assert len(client.get("/v1/me/whatsapp", headers=member).json()["numbers"]) == 2
    assert client.delete("/v1/me/whatsapp", headers=member).json() == {"unlinked": 2}
    assert "isn't linked" in send("Where is my order ORD-1042?")


def test_family_access_is_listed_and_can_be_withdrawn_in_the_demo(client):
    _, h = login(client, "U1001")
    listing = client.get("/v1/consents", headers=h).json()
    assert [m["relation"] for m in listing["members"]] and "available" in listing
    live = next(c for c in listing["consents"] if not c["revoked"])
    assert client.post(f"/v1/consents/{live['consent_id']}/revoke", headers=h).status_code == 200
    after = client.get("/v1/consents", headers=h).json()
    assert all(c["revoked"] for c in after["consents"] if c["consent_id"] == live["consent_id"])
    assert after["receipts"][0]["action"] == "revoke"


def test_logout_ends_the_session(client):
    _, h = login(client, "U1001")
    assert client.get("/v1/me", headers=h).status_code == 200
    assert client.post("/v1/auth/logout", headers=h).status_code == 200
    assert client.get("/v1/me", headers=h).status_code == 401


def test_delete_account_removes_it_everywhere(client):
    signup = {"name": "Meera Iyer", "email": "del@example.com", "password": "care-pass-123", "city": "Pune"}
    r = client.post("/v1/auth/dev-signup", json=signup)
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    second = client.post("/v1/auth/dev-signin", json={"email": signup["email"], "password": signup["password"]}).json()
    ask(client, h, "hello", "d1")
    agent = client.app.state.agent
    agent.document_intake.draft(r.json()["sub"], "rx.pdf", "application/pdf", _pdf("Paracetamol 650"))
    done = client.delete("/v1/me/account", headers=h)
    assert done.status_code == 200, done.text
    assert done.json()["deleted"] is True
    assert agent.document_intake.export(r.json()["sub"]) == []
    assert client.post("/v1/auth/dev-signin", json={"email": signup["email"], "password": signup["password"]}).status_code == 401
    assert client.get("/v1/me", headers={"Authorization": f"Bearer {second['token']}"}).status_code == 401


def test_demo_family_cannot_be_deleted_as_an_account(client):
    _, h = login(client, "U1001")
    assert client.delete("/v1/me/account", headers=h).status_code == 400


def test_expired_sandboxes_are_removed(client):
    from sahay.store.sandbox import sweep_sandboxes

    body, h = login(client, "U1003")
    ask(client, h, "Where is my order ORD-3001?", "s1")
    agent = client.app.state.agent
    sql = agent.deps.sql

    async def expire_and_sweep():
        await sql.execute("domain", "UPDATE demo_sandboxes SET created_at=0 WHERE user_id=?", (body["sub"],))
        await sweep_sandboxes(agent)
        left = [await sql.fetch("domain", f"SELECT 1 AS hit FROM {table} WHERE {column}=?", (body["sub"],))
                for table, column in (("users", "user_id"), ("orders", "user_id"), ("members", "account_user_id"),
                                      ("demo_sandboxes", "user_id"))]
        base = await sql.fetch("domain", "SELECT order_id FROM orders WHERE user_id='U1003'")
        return left, base

    left, base = client.portal.call(expire_and_sweep)
    assert left == [[], [], [], []] and base


def test_visitor_tokens_cannot_be_forged():
    visitor, signed = read_visitor("secret", None)
    assert read_visitor("secret", signed) == (visitor, signed)
    assert read_visitor("secret", f"{visitor}.{'0' * 32}")[0] != visitor
    assert read_visitor("other-secret", signed)[0] != visitor
    assert read_visitor("secret", sign_visitor("secret", visitor))[0] == visitor


def test_demo_mode_needs_a_strong_secret():
    base = {"env": "demo", "dev_login": True, "database_url": "postgresql://x", "otp_provider": "none"}
    with pytest.raises(RuntimeError, match="AUTH_SECRET"):
        check_settings(get_settings().model_copy(update=base | {"auth_secret": "short"}))
    with pytest.raises(RuntimeError, match="OPS_KEY"):
        check_settings(get_settings().model_copy(update=base | {"auth_secret": "x" * 32, "ops_key": "abc"}))
    check_settings(get_settings().model_copy(update=base | {"auth_secret": "x" * 32, "ops_key": None}))


def test_demo_mode_starts_without_a_database(monkeypatch):
    """The free demo has no database: the API runs on SQLite, and the tool store must open."""
    from sahay.mcp_servers import servers

    settings = get_settings().model_copy(update={
        "env": "demo", "dev_login": True, "database_url": None, "auth_secret": "x" * 32, "otp_provider": "none"})
    check_settings(settings)
    monkeypatch.setattr(servers, "_store", None)
    monkeypatch.setattr(servers, "get_settings", lambda: settings)
    assert servers.store() is not None


def test_demo_does_not_publish_the_api_surface():
    from fastapi.testclient import TestClient

    from sahay.main import create_app

    paths = ("/docs", "/redoc", "/openapi.json")
    for env, status in (("demo", 404), ("dev", 200)):
        client = TestClient(create_app(get_settings().model_copy(update={"env": env})))  # no startup needed
        assert [client.get(path).status_code for path in paths] == [status] * 3, env


async def test_daily_call_cap_falls_back_to_the_offline_engine(agent):
    from sahay.llm.base import LLMResponse
    from sahay.store.usage import CallQuota

    class Real:
        name = "gemini"
        calls = 0

        async def generate(self, **kw):
            Real.calls += 1
            return LLMResponse(text="real", tool_calls=[], tokens_in=1, tokens_out=1, model=kw["model"])

    router = agent.deps.router
    router.provider, router.quota = Real(), CallQuota(agent.deps.sql, total=2, per_user=0)
    answers = [await router.generate(tier="fast", system="s", messages=[{"role": "user", "content": "hi"}],
                                     task="smalltalk") for _ in range(3)]
    assert Real.calls == 2 and [a.text == "real" for a in answers] == [True, True, False]


async def test_per_user_cap_does_not_spend_the_total(agent):
    from sahay.store.usage import CallQuota

    quota = CallQuota(agent.deps.sql, total=3, per_user=1)
    assert [await quota.take("a"), await quota.take("a"), await quota.take("b"), await quota.take("c")] == [
        True, False, True, True]


def _pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)


def test_a_member_reads_their_own_requests_and_cannot_reply(client):
    _, h = login(client, "U1001")
    client.post("/v1/chat", headers=h, json={"message": "I have severe chest pain", "thread_id": "care-1"})
    mine = client.get("/v1/me/handoffs", headers=h).json()
    assert mine and set(mine[0]) == {"ticket_id", "status", "urgent", "created_at", "replies"} and mine[0]["urgent"]
    assert client.post(f"/v1/handoffs/{mine[0]['ticket_id']}/reply", headers=h, json={"message": "x"}).status_code == 403
