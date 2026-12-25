"""E-mail goes through the outbox, never carries health data, and never leaves without a provider key."""

import json

import httpx
import pytest
from cryptography.fernet import Fernet

from sahay.channels.dispatch import by_channel
from sahay.channels.email import EmailChannel, invitation, mask, report_ready
from sahay.channels.outbox import Outbox
from sahay.channels.worker import OutboxWorker
from sahay.config import Settings

LINK = "https://app.test/join#secret-token-0123456789"
READY = {"env": "dev", "email_api_key": "re_key", "email_from": "Sahay <no-reply@sahay.test>", "outbox_encryption_key": Fernet.generate_key().decode()}


def _rows(outbox):
    return outbox.db.execute("SELECT recipient, body, payload, status FROM outbox").fetchall()


@pytest.mark.parametrize("missing", ["email_api_key", "email_from", "outbox_encryption_key"])
async def test_without_the_full_setup_an_email_is_simulated_and_the_link_is_not_stored(tmp_path, missing):
    outbox = Outbox(str(tmp_path / "o.sqlite"))
    channel = EmailChannel(Settings(**{**READY, missing: None}), outbox)
    assert await channel.send("asha@city.test", invitation("City Hospital", LINK, 7), kind="invitation") == "simulated"
    assert _rows(outbox) == [("a***@city.test", "City Hospital invites you to Sahay", "{}", "simulated")]


async def test_the_public_demo_never_sends(tmp_path):
    assert EmailChannel(Settings(**{**READY, "env": "demo"}), Outbox(str(tmp_path / "o.sqlite"))).ready is False


async def test_a_queued_email_is_sealed_and_the_worker_sends_it_once(tmp_path):
    outbox, seen = Outbox(str(tmp_path / "o.sqlite")), []

    def provider(request):
        seen.append((request.headers["authorization"], request.headers["idempotency-key"], json.loads(request.content)))
        return httpx.Response(200, json={"id": "x"})
    channel = EmailChannel(Settings(**READY), outbox, httpx.AsyncClient(transport=httpx.MockTransport(provider)))
    letter = invitation("City Hospital", LINK, 7)
    for _ in range(2):
        assert await channel.send("asha@city.test", letter, kind="invitation", dedupe_key="invite:1") == "queued"
    assert "secret-token" not in str(_rows(outbox)) and "asha" not in str(_rows(outbox))
    worker = OutboxWorker(outbox, by_channel({"email": channel.deliver_outbox}))
    assert await worker.dispatch_once() and not await worker.dispatch_once()
    (key, row_id, body), = seen
    assert key == "Bearer re_key" and row_id.startswith("OUT-")
    assert body["to"] == ["asha@city.test"] and LINK in body["text"] and LINK in body["html"]
    assert _rows(outbox)[0][3] == "sent"


async def test_a_refused_email_is_tried_again_and_the_error_holds_no_address(tmp_path):
    outbox = Outbox(str(tmp_path / "o.sqlite"))
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(422, text="asha@city.test is bad")))
    channel = EmailChannel(Settings(**READY), outbox, http)
    await channel.send("asha@city.test", invitation("City Hospital", LINK, 7), kind="invitation")
    await OutboxWorker(outbox, by_channel({"email": channel.deliver_outbox})).dispatch_once()
    status, error = outbox.db.execute("SELECT status, error FROM outbox").fetchone()
    assert status == "retry" and error == "e-mail provider answered 422"


async def test_an_unknown_channel_is_an_error_and_not_a_silent_success(tmp_path):
    with pytest.raises(ValueError):
        await by_channel({})({"channel": "pigeon"})


@pytest.mark.parametrize("bad", ["a@x.test,b@x.test", "Asha <a@x.test>", "a@x.test\nBcc: b@x.test", "no-address", "a@@x.test"])
async def test_only_one_plain_address_is_accepted(tmp_path, bad):
    with pytest.raises(ValueError):
        await EmailChannel(Settings(**READY), Outbox(str(tmp_path / "o.sqlite"))).send(bad, invitation("C", LINK, 7), kind="x")


def test_a_letter_escapes_html_and_a_report_letter_says_nothing_about_health():
    assert "<b>" not in invitation("<b>Bad</b>", LINK, 1).html()
    text = report_ready("City Hospital", LINK, 7).text()
    assert "birth date" in text and "112" in text and mask("asha@city.test") == "a***@city.test"
