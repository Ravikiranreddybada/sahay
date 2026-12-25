"""A client's systems and staff hear that something happened, once, and never about whom."""

import asyncio
import base64
import hashlib
import hmac
import json

import httpx
import pytest
from cryptography.fernet import Fernet

from sahay.connections import rotate
from sahay.connections.outbound import Outbound, set_outbound
from sahay.connections.vault import Vault
from sahay.tenancy import events
from tests.test_client_connections import patient_of, say
from tests.test_live_people import add, new_client
from tests.test_live_people import client as client  # noqa: F401 - fixture
from tests.test_org_reports import mail as mail  # noqa: F401 - fixture

URL = "https://hooks.hospital.test/sahay"


class Receiver:
    def __init__(self):
        self.status, self.got = 204, []

    def __call__(self, request):
        self.got.append((dict(request.headers), request.content))
        return httpx.Response(self.status, text="thanks, not json")


@pytest.fixture
def receiver():
    fake = Receiver()
    set_outbound(Outbound(lambda host, port: ("93.184.216.34",), httpx.MockTransport(fake)))
    yield fake
    set_outbound(None)


def sql(client, text, args=()):  # noqa: F811
    return client.portal.call(client.app.state.agent.deps.sql.execute, "domain", text, args)


def run(client):  # noqa: F811
    state = client.app.state
    return client.portal.call(events.run_once, state.agent.deps, state.channels.email, state.settings)


def due(client):  # noqa: F811
    sql(client, "UPDATE webhook_sends SET next_at=0 WHERE status='waiting'")


def hook(client, owner, url=URL):  # noqa: F811
    r = client.post("/v1/org/webhooks", headers=owner, json={"url": url})
    assert r.status_code == 201, r.text
    return r.json()


def test_a_webhook_is_signed_and_names_nobody(client, receiver):  # noqa: F811
    org_id, owner = new_client(client, "Hook Hospital", "o@hook.test")
    made = hook(client, owner)
    patient = patient_of(client, org_id, "pat@hook.test")
    assert "112" in say(client, patient, "I have crushing chest pain")["answer"]
    run(client)
    run(client)
    [(headers, body)] = receiver.got
    key = base64.b64decode(made["secret"].removeprefix("whsec_"))
    text = f"{headers['webhook-id']}.{headers['webhook-timestamp']}.".encode() + body
    assert headers["webhook-signature"] == "v1," + base64.b64encode(hmac.new(key, text, hashlib.sha256).digest()).decode()
    message = json.loads(body)
    assert message["type"] == "care_request.created" and message["data"].pop("id").startswith("HND-")
    assert message["data"] == {"urgent": True, "organisation": org_id} and set(message) == {"type", "timestamp", "data"}
    listed = client.get("/v1/org/webhooks", headers=owner)
    assert listed.json()["webhooks"][0]["last"]["status"] == "sent" and "secret" not in listed.text


def test_a_failed_message_is_tried_again_and_then_given_up(client, receiver):  # noqa: F811
    _, owner = new_client(client, "Retry Hospital", "o@retry.test")
    hook(client, owner)
    receiver.status = 400
    assert client.post("/v1/org/work-reports", headers=owner, json={"every": "week"}).status_code == 201
    run(client)
    run(client)
    assert len(receiver.got) == 1  # it waits before the next try
    due(client)
    receiver.status = 200
    run(client)
    first, second = (json.loads(b)["data"] for _, b in receiver.got)
    assert first == second and receiver.got[0][0]["webhook-id"] == receiver.got[1][0]["webhook-id"]
    sql(client, "UPDATE webhook_sends SET status='waiting', next_at=0, tries=?", (events.MAX_TRIES - 1,))
    receiver.status = 400
    run(client)
    due(client)
    count = len(receiver.got)
    run(client)
    assert len(receiver.got) == count
    assert client.get("/v1/org/webhooks", headers=owner).json()["webhooks"][0]["last"]["status"] == "failed"


def test_only_an_owner_adds_a_webhook_and_no_other_client_can_use_it(client, receiver):  # noqa: F811
    _, owner = new_client(client, "Mine Hospital", "o@mine.test")
    _, other = new_client(client, "Theirs Hospital", "o@theirs.test")
    admin, staff = add(client, owner, "a@mine.test", "admin"), add(client, owner, "s@mine.test", "staff")
    assert [client.post("/v1/org/webhooks", headers=h, json={"url": URL}).status_code for h in (admin, staff)] == [403, 403]
    assert client.get("/v1/org/webhooks", headers=staff).status_code == 403
    for bad in ("http://hooks.hospital.test/x", "https://u:p@hooks.test/", "https://hooks.test/?key=1", "https://hooks.test:22/"):
        assert client.post("/v1/org/webhooks", headers=owner, json={"url": bad}).status_code == 422
    hook_id = hook(client, owner)["hook_id"]
    assert client.post(f"/v1/org/webhooks/{hook_id}/test", headers=owner).json()["passed"] is True
    receiver.status = 404
    assert client.post(f"/v1/org/webhooks/{hook_id}/test", headers=owner).json() == {"passed": False, "detail": events.SAID["missing"]}
    assert client.post(f"/v1/org/webhooks/{hook_id}/test", headers=other).status_code == 404
    assert client.delete(f"/v1/org/webhooks/{hook_id}", headers=other).status_code == 404
    for _ in range(events.MAX_HOOKS - 1):
        hook(client, owner)
    assert client.post("/v1/org/webhooks", headers=owner, json={"url": URL}).status_code == 409
    assert client.delete(f"/v1/org/webhooks/{hook_id}", headers=owner).status_code == 200


def test_a_webhook_never_goes_to_a_private_address(client):  # noqa: F811
    _, owner = new_client(client, "Inside Hospital", "o@inside.test")
    hook_id = hook(client, owner)["hook_id"]
    set_outbound(Outbound(lambda host, port: ("10.0.0.5",), httpx.MockTransport(lambda r: pytest.fail("it was sent"))))
    try:
        assert client.post(f"/v1/org/webhooks/{hook_id}/test", headers=owner).json() == {"passed": False, "detail": events.SAID["address"]}
    finally:
        set_outbound(None)


def test_staff_choose_their_alerts_and_get_each_one_once(client, mail):  # noqa: F811
    org_id, owner = new_client(client, "Bell Hospital", "o@bell.test")
    every, urgent = add(client, owner, "all@bell.test", "staff"), add(client, owner, "urgent@bell.test", "staff")
    gone = add(client, owner, "gone@bell.test", "staff")
    patient = patient_of(client, org_id, "pat@bell.test")
    for who, level in ((every, "all"), (urgent, "urgent"), (gone, "all")):
        assert client.post("/v1/org/alerts", headers=who, json={"level": level}).json() == {"level": level}
    assert client.post("/v1/org/alerts", headers=patient, json={"level": "all"}).status_code in (403, 404)
    person = next(p for p in client.get("/v1/org/people", headers=owner).json()["people"] if p["email"] == "gone@bell.test")
    assert client.delete(f"/v1/org/people/{person['person_id']}", headers=owner).status_code == 200
    say(client, patient, "I want to talk to a human", "a")
    run(client)
    run(client)
    assert [to for to, _ in mail.sent.values()] == ["all@bell.test"]
    say(client, patient, "I have crushing chest pain", "b")
    run(client)
    texts = [text for to, text in mail.sent.values()]
    assert sorted(to for to, _ in mail.sent.values()) == ["all@bell.test", "all@bell.test", "urgent@bell.test"]
    assert not any(word in text for text in texts for word in ("chest", "Pat Ient", "pat@bell.test"))
    assert client.post("/v1/org/alerts", headers=every, json={"level": "off"}).status_code == 200
    assert client.get("/v1/org/alerts", headers=every).json()["level"] == "off"


def test_no_alert_when_e_mail_cannot_leave(client):  # noqa: F811
    _, owner = new_client(client, "Mute Hospital", "o@mute.test")
    assert client.post("/v1/org/alerts", headers=owner, json={"level": "all"}).status_code == 409


def test_a_webhook_secret_moves_to_a_new_key(client):  # noqa: F811
    org_id, owner = new_client(client, "Spin Hospital", "o@spin.test")
    made = hook(client, owner)
    db = client.app.state.agent.deps.sql
    old, new = Fernet.generate_key(), Fernet.generate_key()

    async def turn():
        kept = {t: await db.fetch("domain", f"SELECT * FROM {t}") for t in ("webhooks", "org_connections")}
        await db.execute("domain", "UPDATE webhooks SET secret='' WHERE hook_id<>?", (made["hook_id"],))
        await db.execute("domain", "UPDATE org_connections SET secret=''", ())
        await db.execute("domain", "UPDATE webhooks SET secret=? WHERE hook_id=?", (Vault([old]).seal(org_id, made["hook_id"], made["secret"]), made["hook_id"]))
        await rotate.rotate_all(db, Vault([new, old]))
        row = (await db.fetch("domain", "SELECT secret FROM webhooks WHERE hook_id=?", (made["hook_id"],)))[0]
        for r in kept["webhooks"]:
            await db.execute("domain", "UPDATE webhooks SET secret=? WHERE hook_id=?", (r["secret"], r["hook_id"]))
        for r in kept["org_connections"]:
            await db.execute("domain", "UPDATE org_connections SET secret=? WHERE connection_id=?", (r["secret"], r["connection_id"]))
        return Vault([new]).open(org_id, made["hook_id"], row["secret"])

    assert client.portal.call(turn) == made["secret"]


def test_one_bad_address_does_not_stop_the_others(client, mail, monkeypatch):  # noqa: F811
    org_id, owner = new_client(client, "Split Hospital", "o@split.test")
    for name in ("bad", "good"):
        client.post("/v1/org/alerts", headers=add(client, owner, f"{name}@split.test", "staff"), json={"level": "all"})
    patient, down, real = patient_of(client, org_id, "pat@split.test"), [True], mail.send

    async def send(to, letter, **more):
        if to == "bad@split.test":
            raise ValueError("not an address")
        if down[0]:
            raise RuntimeError("queue is down")
        return await real(to, letter, **more)

    monkeypatch.setattr(mail, "send", send)
    say(client, patient, "I have crushing chest pain")
    run(client)
    assert mail.sent == {}
    down[0] = False
    run(client)  # the queue is back: the good address gets it, and the bad one does not block the next event
    assert [to for to, _ in mail.sent.values()] == ["good@split.test"]
    left = client.portal.call(client.app.state.agent.deps.sql.fetch, "domain", "SELECT told FROM org_events WHERE org_id=?", (org_id,))
    assert left == [{"told": 1}]


def test_a_name_with_an_apostrophe_is_an_address():
    from sahay.channels.email import ADDRESS

    assert ADDRESS.fullmatch("o'brien@hospital.test")
    assert not any(ADDRESS.fullmatch(x) for x in ("a@b.test, c@d.test", "A <a@b.test>", "a@b.test\nBcc: c@d.test"))


def test_a_message_that_waits_for_a_free_place_keeps_its_full_time(monkeypatch):
    import time

    limits = []

    class Slow:
        def post(self, url, body, *, key, deadline, headers):
            limits.append(deadline - time.monotonic())
            time.sleep(0.05)

    monkeypatch.setattr(events, "outbound", lambda: Slow())
    vault = Vault([Fernet.generate_key()])
    hook_row = {"org_id": "c-1", "hook_id": "WH-1", "url": URL, "secret": vault.seal("c-1", "WH-1", "whsec_" + base64.b64encode(b"k" * 32).decode())}
    event = {"event_id": "EV-1", "kind": "test", "ref": "r", "urgent": 0, "at": 0.0}

    async def many():
        return await asyncio.gather(*(events.send(vault, hook_row, event) for _ in range(24)))

    assert asyncio.run(many()) == [""] * 24
    assert min(limits) > events.SEND_S - 0.04
