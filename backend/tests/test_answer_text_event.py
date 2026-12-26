"""The checked answer is sent as soon as it is ready, before the turn is saved. Unchecked model text is never sent."""

from __future__ import annotations

import json

from tests.test_tenancy import client, login  # noqa: F401


async def events(agent, message: str, thread: str) -> list[dict]:
    return [e async for e in agent.stream_turn(user_id="U1001", thread_id=thread, message=message)]


def texts(found: list[dict]) -> list[dict]:
    return [e for e in found if e["type"] == "text"]


async def test_the_answer_comes_before_the_final_event_with_the_same_words(agent):
    found = await events(agent, "What medicines am I taking?", "words")
    [early] = texts(found)
    final = found[-1]
    assert final["type"] == "final" and early["text"] == final["result"]["answer"]
    assert early["whole"] is False and found.index(early) < len(found) - 1


async def test_an_emergency_is_shown_whole(agent):
    [early] = texts(await events(agent, "I have crushing chest pain and cannot breathe", "urgent"))
    assert early["whole"] is True and "112" in early["text"]


async def test_nothing_is_sent_early_for_a_change_that_waits_for_a_yes(agent):
    found = await events(agent, "cancel my order ORD-1042", "card")
    assert found[-1]["result"]["status"] == "needs_confirmation" and not texts(found)


def test_the_stream_route_sends_the_text_before_the_final_event(client):  # noqa: F811
    _, member = login(client, "sunrise")
    body = client.post("/v1/chat/stream", json={"message": "What are the visiting hours?", "thread_id": "sse"}, headers=member).text
    sent = [json.loads(line[6:])["type"] for line in body.splitlines() if line.startswith("data: ")]
    assert sent.index("text") < sent.index("final")


def test_an_answer_with_choices_is_not_sent_early(client):  # noqa: F811
    _, member = login(client, "sunrise")
    body = client.post("/v1/chat/stream", json={"message": "Find a cardiologist", "thread_id": "pick"}, headers=member).text
    sent = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]
    assert sent[-1]["result"]["choices"] and "text" not in [e["type"] for e in sent]
