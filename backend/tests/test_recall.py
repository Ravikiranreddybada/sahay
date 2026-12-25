"""The assistant can say what it was just asked, from the conversation and with no model."""

import pytest

from sahay.agent.recall import last_request
from tests.test_tenancy import ask, client, confirm, login  # noqa: F401

SAID = [{"role": "user", "content": "Refill Glycomet 500"}, {"role": "assistant", "content": "I recorded the request."}]


@pytest.mark.parametrize("query", ["what did I just ask you to do?", "What was my last question?", "what have I asked for", "maine kya pucha tha?"])
def test_the_last_request_is_quoted(query):
    assert last_request(query, SAID) == "You asked: “Refill Glycomet 500”\n\nMy reply was: “I recorded the request.”"


@pytest.mark.parametrize("query", ["what did I ask the doctor about", "what did my doctor ask me to do?", "what is a refill"])
def test_other_questions_are_not_taken(query):
    assert last_request(query, SAID) is None


def test_the_first_message_has_nothing_before_it():
    assert last_request("what did I just ask?", []) == "This is your first message in this chat."


def test_after_a_confirmed_refill_the_chat_remembers_it(client):  # noqa: F811
    _, member = login(client, "sunrise")
    assert ask(client, member, "Refill Glycomet 500", "memory")["status"] == "needs_confirmation"
    confirm(client, member, "memory")
    told = ask(client, member, "what did I just ask you to do?", "memory")
    assert "Refill Glycomet 500" in told["answer"] and not told["tools"]
