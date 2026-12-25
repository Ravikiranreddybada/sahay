"""Phase E emergency safety: history/paperwork context, thresholds, language and model check."""

from __future__ import annotations

import pytest

from sahay.safety.triage import triage, unsupported_script
from sahay.safety.urgency import UrgencyAssessment, UrgencyCheck, model_raises_urgency


@pytest.mark.parametrize("text", [
    "I had a heart attack last year and now I have chest pain",
    "I had a heart attack last year, I have chest pain",
    "He had a stroke, what should I do? He has insurance",
    "my dad had a heart attack, send an ambulance",
    "I had a stroke in 2020 and my face is drooping",
    "heart attack claim aside, he is not breathing",
    "my blood sugar is 38",
])
def test_history_or_paperwork_never_hides_a_present_emergency(text: str) -> None:
    assert triage(text).emergency, text


@pytest.mark.parametrize("text", [
    "I had a heart attack last year, show my reports",
    "I need a stroke insurance claim form",
    "Is my sugar of 6.1 high?",
    "my sugar was 5.8 last month",
    "take the sugar 5 days a week",
    "water is leaking from my AC",
])
def test_ordinary_messages_do_not_raise(text: str) -> None:
    assert not triage(text).emergency, text


@pytest.mark.parametrize("text,script", [
    ("నా ఆర్డర్ ఎక్కడ ఉంది", "Telugu"), ("என் ஆர்டர் எங்கே", "Tamil"), ("আমার অর্ডার কোথায়", "Bengali"),
    ("where is my order", None), ("मेरा ऑर्डर कहाँ है", None), ("order ORD-1042 అని", None),
])
def test_unsupported_script_detection(text: str, script: str | None) -> None:
    assert unsupported_script(text) == script


class _Router:
    def __init__(self, mode: str) -> None:
        self.mode = mode


async def test_model_check_is_not_called_offline(monkeypatch) -> None:
    async def explode(*_a, **_k):
        raise AssertionError("model called in offline mode")

    monkeypatch.setattr("sahay.safety.urgency.structured", explode)
    assert await model_raises_urgency(_Router("offline"), "help") == UrgencyCheck()


async def test_model_check_raises_and_a_failure_is_not_a_no(monkeypatch) -> None:
    async def yes(*_a, **_k):
        return UrgencyAssessment(emergency=True, category="self_harm")

    async def boom(*_a, **_k):
        raise RuntimeError("provider down")

    monkeypatch.setattr("sahay.safety.urgency.structured", yes)
    assert await model_raises_urgency(_Router("gemini"), "x") == UrgencyCheck("self_harm")
    monkeypatch.setattr("sahay.safety.urgency.structured", boom)
    assert await model_raises_urgency(_Router("gemini"), "x") == UrgencyCheck(unavailable=True)


async def test_unsupported_language_turn_shows_numbers(agent) -> None:
    result = await agent.run_turn(user_id="U1001", thread_id="t-lang", message="నా ఆర్డర్ ఎక్కడ ఉంది")
    assert "112" in result["answer"] and result["intent"] == "unsupported_language"


async def test_telugu_emergency_escalates_in_the_graph(agent) -> None:
    result = await agent.run_turn(user_id="U1001", thread_id="t-te", message="పాము కరిచింది")
    assert result["status"] == "escalated"
