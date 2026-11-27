import time
import asyncio

import httpx

from sahay.channels.outbox import Outbox
from sahay.channels.whatsapp import WhatsAppChannel
from sahay.channels.worker import OutboxWorker
from sahay.config import Settings


def test_outbox_lease_prevents_duplicate_workers_and_recovers_after_expiry(tmp_path):
    outbox = Outbox(str(tmp_path / "channels.sqlite"))
    mid = outbox.record(channel="whatsapp", recipient="9198", user_id="U1", kind="reply", body="hello", payload={}, status="pending")
    now = time.time()

    first = outbox.claim("worker-a", lease_s=10, now=now)
    assert first and first["id"] == mid
    assert outbox.claim("worker-b", now=now + 1) is None

    # A failed worker schedules a retry; a different worker can only take it
    # after the deterministic exponential backoff has elapsed.
    assert outbox.mark_retry(mid, "worker-a", "provider timeout", now=now)
    assert outbox.claim("worker-b", now=now + 1) is None
    retry = outbox.claim("worker-b", now=now + 2)
    assert retry and retry["id"] == mid
    assert outbox.mark_sent(mid, "worker-b")
    assert outbox.claim("worker-c", now=now + 999) is None


def test_outbox_claim_allows_lease_expiry_recovery(tmp_path):
    outbox = Outbox(str(tmp_path / "channels.sqlite"))
    mid = outbox.record(channel="whatsapp", recipient="9198", user_id="U1", kind="reply", body="hello", payload={}, status="pending")
    now = time.time()
    assert outbox.claim("worker-a", lease_s=10, now=now)["id"] == mid
    assert outbox.claim("worker-b", now=now + 10)["id"] == mid


def test_worker_marks_delivery_and_retries_failures(tmp_path):
    outbox = Outbox(str(tmp_path / "channels.sqlite"))
    sent: list[str] = []

    async def sender(message):
        sent.append(message["id"])

    good = outbox.record(channel="whatsapp", recipient="9198", user_id="U1", kind="reply", body="hello", payload={}, status="pending")
    assert asyncio.run(OutboxWorker(outbox, sender, worker_id="test").dispatch_once())
    assert sent == [good]
    assert outbox.list()[0]["status"] == "sent"

    async def failing_sender(message):
        raise TimeoutError("provider down")

    bad = outbox.record(channel="whatsapp", recipient="9198", user_id="U1", kind="reply", body="hello", payload={}, status="pending")
    assert asyncio.run(OutboxWorker(outbox, failing_sender, worker_id="test").dispatch_once())
    failed = next(row for row in outbox.list() if row["id"] == bad)
    assert failed["status"] == "retry" and failed["attempts"] == 1


def test_whatsapp_provider_delivery_is_deferred_to_the_outbox_worker(tmp_path):
    async def run() -> None:
        calls: list[httpx.Request] = []

        async def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(200, json={"messages": [{"id": "wamid.provider"}]})

        outbox = Outbox(str(tmp_path / "channels.sqlite"))
        settings = Settings(whatsapp_access_token="token", whatsapp_phone_number_id="number")
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            channel = WhatsAppChannel(settings, object(), outbox, http=http)
            message_id = await channel.send_text("9198", "U1", "hello")
            assert calls == []  # FastAPI process only persists the durable work item.
            assert outbox.list()[0]["status"] == "pending"
            assert await OutboxWorker(outbox, channel.deliver_outbox, worker_id="test").dispatch_once()
        assert calls and calls[0].headers["authorization"] == "Bearer token"
        assert next(row for row in outbox.list() if row["id"] == message_id)["status"] == "sent"

    asyncio.run(run())
