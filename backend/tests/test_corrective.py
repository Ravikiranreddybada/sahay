"""Two searches joined into one list, and the one wider search after nothing useful was found."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sahay.agent.schemas import AnswerOut
from sahay.rag.fuse import fuse, variants
from sahay.rag.index import Hit


def hit(name, score=0.03):
    return Hit(SimpleNamespace(id=name), score, None, None)


def ids(hits):
    return [h.chunk.id for h in hits]


def test_the_same_words_are_searched_once():
    assert variants("Refund  time", "refund time", "", "paise kab") == ["Refund time", "paise kab"]


def test_a_passage_that_both_searches_found_comes_first():
    assert ids(fuse([[hit("a"), hit("b")], [hit("b"), hit("c")]], 2)) == ["b", "a"]


def test_one_search_is_not_changed():
    hits = [hit("a", 0.9), hit("b", 0.1)]
    assert fuse([hits], 5) == hits


def test_a_joined_hit_keeps_its_best_score():
    assert fuse([[hit("a", 0.01)], [hit("a", 0.05)]], 5)[0].score == 0.05


class Search:
    """The real index behind a log, with a choice of what the first search finds."""

    def __init__(self, deps, first=None):
        self.real, self.first, self.calls = deps.search, first, []

    async def __call__(self, org_id, query, **kwargs):
        self.calls.append((query, kwargs["top_k"], kwargs["intent"]))
        if self.first is not None and len(self.calls) == 1:
            return self.first
        return await self.real(org_id, query, **kwargs)


QUESTION = "What is the refund timeline for a cancelled lab test?"


async def ask(agent, text=QUESTION, thread="c1"):
    return await agent.run_turn(user_id="U1001", thread_id=thread, message=text)


@pytest.fixture
def search(agent, monkeypatch):
    def use(first=None, **flags):
        for name, value in flags.items():
            monkeypatch.setattr(agent.deps.settings, name, value)
        log = Search(agent.deps, first)
        monkeypatch.setattr(agent.deps, "search", log)
        return log
    return use


async def test_an_empty_search_is_tried_once_more_and_wider(agent, search):
    log = search(first=[], corrective_rag=True)
    res = await ask(agent)
    assert len(log.calls) == 2
    assert log.calls[1][1] == 2 * log.calls[0][1] and log.calls[1][2] is None
    assert not res["abstained"]


async def test_without_the_flag_there_is_one_search(agent, search):
    log = search(first=[])
    res = await ask(agent)
    assert len(log.calls) == 1 and res["abstained"]


def unsure(monkeypatch, says):
    """The answer model says these, one after the other. The other calls stay real."""
    from sahay.agent.nodes import write
    real, asked = write.structured, []

    async def fake(router, schema, **kwargs):
        if schema is not AnswerOut:
            return await real(router, schema, **kwargs)
        asked.append(kwargs["hints"]["evidence"])
        return says[len(asked) - 1] if len(asked) <= len(says) else await real(router, schema, **kwargs)
    monkeypatch.setattr(write, "structured", fake)
    return asked


NO = AnswerOut(answer="I am not sure about this.", citations=[], abstained=True, follow_up=None)


async def test_i_do_not_know_starts_one_wider_search_and_never_two(agent, search, monkeypatch):
    log = search(corrective_rag=True)
    asked = unsure(monkeypatch, [NO, NO, NO])
    res = await ask(agent)
    assert len(log.calls) == 2 and len(asked) == 2 and res["abstained"]
    assert {e["id"] for e in asked[1]} != {e["id"] for e in asked[0]}


async def test_the_model_is_not_asked_again_when_nothing_new_was_found(agent, search, monkeypatch):
    log = search(corrective_rag=True)
    monkeypatch.setattr(agent.deps, "search", lambda *a, **k: same(log, *a, **k))

    async def same(inner, org_id, query, **kwargs):
        return await inner(org_id, query, **{**kwargs, "top_k": 2, "intent": "refund_cancel"})
    asked = unsure(monkeypatch, [NO, NO])
    res = await ask(agent)
    assert len(log.calls) == 2 and len(asked) == 1 and res["abstained"]


async def test_a_record_answer_and_a_dose_question_are_never_searched_again(agent, search, monkeypatch):
    log = search(corrective_rag=True)
    unsure(monkeypatch, [NO, NO])
    await ask(agent, "Can I double my metformin dose?", "c2")
    assert len(log.calls) <= 1


async def test_two_searches_use_the_own_words_too(agent, search, monkeypatch):
    log = search(multi_query=True)
    from sahay.agent.nodes import understand
    real = understand.structured

    async def rewritten(router, schema, **kwargs):
        out = await real(router, schema, **kwargs)
        return out.model_copy(update={"search_query": "lab test cancellation refund time"}) if hasattr(out, "search_query") else out
    monkeypatch.setattr(understand, "structured", rewritten)
    await ask(agent)
    assert [c[0] for c in log.calls] == ["lab test cancellation refund time", QUESTION]
