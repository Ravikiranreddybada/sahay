"""The neural retrieval clients against the shapes the bundled model servers really return."""
import json

import httpx
import numpy as np

from sahay.rag.chunker import Chunk
from sahay.rag.index import HybridIndex
from sahay.rag.rerank import TEIReranker
from sahay.rag.tei_client import TEIEmbedder
from sahay.reliability.cache import cache_threshold


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _chunk(n: int) -> Chunk:
    return Chunk(id=f"doc{n}#s", doc_id=f"doc{n}", title="T", heading_path="S", text=f"refund text {n}",
                 doc_version="1", effective_date="2020-01-01", review_by=None, intents=[], content_hash=f"h{n}")


def test_reranker_reads_the_bundled_server_reply():
    from model_servers.app import build_app

    class Model:
        def predict(self, pairs):
            return np.array([float(len(text)) for _, text in pairs])

    from fastapi.testclient import TestClient

    import model_servers.app as servers

    original, servers._reranker = servers._reranker, lambda: Model()
    try:
        server = TestClient(build_app("rerank"))
        reranker = TEIReranker("http://testserver", client=server)
        assert reranker.score("q", ["a", "abc"]) == [1.0, 3.0]
    finally:
        servers._reranker = original


def test_strict_embedder_never_mixes_vector_spaces():
    def down(request):
        raise httpx.ConnectError("offline")

    embedder = TEIEmbedder("http://tei", client=_client(down), hashing_fallback=False)
    assert not embedder.embed(["a", "b"]).any()
    index = HybridIndex(embedder)
    index.build([_chunk(1)])
    assert [hit.chunk.id for hit in index.search("refund text")] == ["doc1#s"]  # keyword search still works
    assert index.build([_chunk(1)])["re_embedded"] == 1  # not recorded as embedded, so retried


def test_large_builds_are_sent_in_batches():
    sizes = []

    def handle(request):
        inputs = json.loads(request.content)["inputs"]
        sizes.append(len(inputs))
        return httpx.Response(200, json=[[1.0] + [0.0] * 1023] * len(inputs))

    out = TEIEmbedder("http://tei", client=_client(handle), batch_size=4).embed([str(i) for i in range(10)])
    assert sizes == [4, 4, 2] and out.shape == (10, 1024)


def test_neural_embeddings_need_a_closer_cache_match():
    assert cache_threshold(0.93, "hashing-v2-1024") == 0.93
    assert cache_threshold(0.93, "tei:bge-m3") == 0.97
    assert cache_threshold(0.99, "tei:bge-m3") == 0.99
