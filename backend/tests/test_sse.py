from __future__ import annotations

import asyncio

import pytest

from sahay.obs.sse import SSEReplayBuffer


@pytest.mark.asyncio
async def test_se3_heartbeat_sent_during_idle() -> None:
    broker = SSEReplayBuffer(heartbeat_s=0.01)
    started = asyncio.Event()

    async def producer():
        started.set()
        await asyncio.sleep(0.05)
        yield {"type": "final", "result": {"ok": True}}

    stream = broker.stream("user:thread", producer)
    first = await anext(stream)
    assert first == b": ping\n\n"
    await stream.aclose()


@pytest.mark.asyncio
async def test_se3_events_have_ids() -> None:
    broker = SSEReplayBuffer(heartbeat_s=0.01)

    async def producer():
        yield {"type": "node", "node": "classify"}

    output = [chunk async for chunk in broker.stream("k", producer)]
    assert any(chunk.startswith(b"id: ") and b"data:" in chunk for chunk in output)


@pytest.mark.asyncio
async def test_se3_resume_replays_missed_events() -> None:
    broker = SSEReplayBuffer(heartbeat_s=0.01)
    release = asyncio.Event()

    async def producer():
        yield {"type": "node", "node": "one"}
        await release.wait()
        yield {"type": "node", "node": "two"}

    first_stream = broker.stream("k", producer)
    first = await anext(first_stream)
    first_id = int(first.split(b"\n", 1)[0].split(b": ")[1])
    await first_stream.aclose()
    release.set()
    await asyncio.sleep(0)
    replay = [chunk async for chunk in broker.stream("k", producer, last_event_id=str(first_id))]
    assert any(b'"node":"two"' in chunk for chunk in replay)


@pytest.mark.asyncio
async def test_se3_reconnect_does_not_start_second_turn() -> None:
    broker = SSEReplayBuffer(heartbeat_s=0.01)
    starts = 0
    release = asyncio.Event()

    async def producer():
        nonlocal starts
        starts += 1
        yield {"type": "node", "node": "one"}
        await release.wait()
        yield {"type": "final", "result": {"ok": True}}

    first_stream = broker.stream("k", producer)
    first = await anext(first_stream)
    last_id = first.split(b"\n", 1)[0].split(b": ")[1].decode()
    second_stream = broker.stream("k", producer, last_event_id=last_id)
    await anext(second_stream)
    assert starts == 1
    release.set()
    await first_stream.aclose()
    await second_stream.aclose()
