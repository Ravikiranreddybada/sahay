from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from sahay.main import _ensure_accepting, _wait_for_drain
from sahay.channels.run_worker import process_inbound_job


@pytest.mark.asyncio
async def test_se4_inflight_turn_finishes_after_sigterm() -> None:
    agent = SimpleNamespace(active_turns=1)

    async def finish():
        await asyncio.sleep(0.01)
        agent.active_turns = 0

    task = asyncio.create_task(finish())
    assert await _wait_for_drain(agent, timeout_s=0.1)
    await task


@pytest.mark.asyncio
async def test_se4_new_turn_rejected_while_draining() -> None:
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(draining=True)))
    with pytest.raises(HTTPException) as exc:
        _ensure_accepting(request)
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_se4_worker_releases_lease_on_shutdown() -> None:
    class Jobs:
        failed = False

        async def fail(self, msg_id, owner, error, attempts):
            self.failed = True

    class Channels:
        class WhatsApp:
            async def handle(self, *_args, **_kwargs):
                raise asyncio.CancelledError
        whatsapp = WhatsApp()

    jobs = Jobs()
    job = {"msg_id": "m1", "phone": "123", "body": "x", "attempts": 1}
    with pytest.raises(asyncio.CancelledError):
        await process_inbound_job(jobs, Channels(), job, "owner")
    assert jobs.failed
