"""Hosted embeddings: one request for each text, separate forms for questions and documents, safe failure."""

import json

import httpx
import numpy as np
import pytest

from sahay.config import Settings
from sahay.rag.choose import dense_embedder
from sahay.rag.embed import HashingEmbedder, embed_query
from sahay.rag.gemini_embed import DIM, GeminiEmbedder
from sahay.rag.tei_client import TEIEmbedder


class Google:
    """Answers with the hashed vector of the text, not normalised, so the order of the rows can be checked."""

    def __init__(self, *statuses):
        self.asked, self.statuses = [], list(statuses)

    def __call__(self, request):
        assert request.headers["x-goog-api-key"] == "k" and "k" not in request.url.query.decode()
        body = json.loads(request.content)
        (part,), size = body["content"]["parts"], body["outputDimensionality"]
        self.asked.append(part["text"])
        status = self.statuses.pop(0) if self.statuses else 200
        return httpx.Response(status, json={"embedding": {"values": (HashingEmbedder(size).embed([part["text"]])[0] * 3).tolist()}})


def embedder(google, **more):
    return GeminiEmbedder("gemini-embedding-2", "k", client=httpx.Client(transport=httpx.MockTransport(google)), sleep=lambda s: None, **more)


def test_each_text_is_its_own_request_and_the_rows_keep_their_order():
    google = Google()
    rows = embedder(google).embed(["fever in a child", "refund rules", "cashless claim"])
    assert rows.shape == (3, DIM) and len(google.asked) == 3
    for row, text in zip(rows, ["fever in a child", "refund rules", "cashless claim"], strict=True):
        assert np.allclose(row, HashingEmbedder(DIM).embed([f"title: none | text: {text}"])[0], atol=1e-5)


def test_a_question_has_its_own_form_and_is_asked_once():
    google = Google()
    one = embedder(google)
    assert np.array_equal(embed_query(one, "refund time"), embed_query(one, "refund time"))
    assert google.asked == ["task: search result | query: refund time"]


def test_document_vectors_are_kept_but_a_question_is_not_written(tmp_path):
    google, path = Google(), tmp_path / "v.sqlite"
    first = embedder(google, keep_in=path)
    rows = first.embed(["a", "b"])
    first.embed_query("my secret illness")
    again = Google()
    assert np.array_equal(embedder(again, keep_in=path).embed(["b", "a"]), rows[::-1]) and again.asked == []
    assert first._file.read(["my secret illness"]) == {}


def test_a_busy_service_is_tried_again_for_a_document():
    google = Google(429, 503)
    assert embedder(google).embed(["a"]).any() and len(google.asked) == 3


def test_a_failure_leaves_a_zero_row_and_is_not_kept(tmp_path):
    one = embedder(Google(400), keep_in=tmp_path / "v.sqlite")
    assert not one.embed(["a"]).any()
    assert one.embed(["a"]).any()  # asked again, not read as a kept zero
    broken = embedder(Google(500))
    assert not broken.embed_query("q").any() and broken.failures == 1


def test_a_wrong_size_is_refused():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"embedding": {"values": [1.0, 2.0]}})))
    assert not GeminiEmbedder("m", "k", client=client).embed(["a"]).any()


def test_the_settings_choose_the_embedder(tmp_path, monkeypatch):
    base = {"env": "dev", "data_dir": tmp_path}
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert dense_embedder(Settings(**base)) is None
    assert isinstance(dense_embedder(Settings(**base, tei_endpoint="http://tei", gemini_embedding_model="m")), TEIEmbedder)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        dense_embedder(Settings(**base, gemini_embedding_model="m"))
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert dense_embedder(Settings(**base, gemini_embedding_model="m")).id == "gemini:m:1024"
    with pytest.raises(RuntimeError, match="live client platform"):
        dense_embedder(Settings(**base, gemini_embedding_model="m", platform_live=True))
