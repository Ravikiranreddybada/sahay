"""Two questions in one message, two named medicines, and fewer model calls for fixed commands."""

from __future__ import annotations

import pytest

from sahay.agent.parts import left_over, parts_of
from sahay.agent.routes import is_plain_command
from sahay.llm.base import LLMError
from tests.test_tenancy import ask, client, confirm, login  # noqa: F401


def test_a_message_is_split_only_at_a_second_question():
    assert parts_of("Can she take ibuprofen? Also what are the visiting hours?") == ["Can she take ibuprofen?", "what are the visiting hours?"]
    for one in ("What are the visiting hours?", "What is a blood test? Thanks!", "I also want to know the visiting hours", "Find a cardiologist"):
        assert len(parts_of(one)) == 1, one


def test_the_left_over_part_is_the_one_the_record_does_not_answer():
    both = "My mother takes warfarin. Can she take ibuprofen? Also what are the visiting hours?"
    assert left_over(both, "health_records") == "what are the visiting hours?"
    assert left_over("What medicines do I take?", "health_records") is None


def test_both_parts_are_answered_and_the_named_pair_is_checked(client):  # noqa: F811
    _, member = login(client, "sunrise")
    said = ask(client, member, "My mother takes warfarin. Can she take ibuprofen? Also what are the visiting hours?", "both")["answer"]
    assert "warfarin" in said and "interaction is recorded" in said and "pharmacist" in said, said
    assert "17:00" in said, said


def test_a_person_without_a_record_and_one_medicine_is_still_refused(client):  # noqa: F811
    _, member = login(client, "sunrise")
    said = ask(client, member, "Can my mother take ibuprofen with her medicines?", "one")["answer"]
    assert "No family member" in said


def test_a_write_is_told_in_fixed_words(client):  # noqa: F811
    _, member = login(client, "sunrise")
    ask(client, member, "Refill Glycomet 500", "fixed")
    assert confirm(client, member, "fixed", approved=False)["answer"].startswith("Okay, I have not made any change.")


@pytest.mark.parametrize(("said", "plain"), [
    ("Find a cardiologist", True), ("cancel my appointment", True), ("Show my appointments", True), ("Hello", True),
    ("I have felt very low since the visit", False), ("Refill my last hope", False), ("cancel my appointment, I want to end it all", False),
])
def test_only_a_message_with_no_unknown_word_skips_the_model_check(said, plain):
    assert is_plain_command({"query": said, "org": {"id": "sunrise", "agents": [], "city": "Bengaluru"}}) is plain


async def test_a_used_up_limit_is_not_tried_again(monkeypatch):
    from sahay.config import Settings
    from sahay.llm.router import ModelRouter

    class Limited:
        name, calls = "gemini", 0

        async def generate(self, **_):
            Limited.calls += 1
            raise LLMError("429", kind="quota")

    router = ModelRouter(Settings(llm_provider="offline"), Limited())
    await router.generate(tier="fast", system="s", messages=[{"role": "user", "content": "hi"}], task="smalltalk")
    assert Limited.calls == 2  # once on the main model and once on the backup, which has its own limit


def test_a_named_medicine_from_the_own_list_keeps_its_order_number(client):  # noqa: F811
    _, member = login(client, "default")
    said = ask(client, member, "can I take Combiflam with my Dolo?", "order")["answer"]
    assert "(order ORD-104" in said and "doubles" in said, said
