import httpx
import numpy as np

from sahay.rag.embed import HashingEmbedder
from sahay.rag.index import HybridIndex
from sahay.rag.tei_client import TEIEmbedder
from sahay.reliability.cache import SemanticCache


def test_m1_index_rebuilds_on_embedder_id_change() -> None:
    from sahay.rag.chunker import Chunk

    chunk = Chunk(id="doc:1", doc_id="doc", title="Title", heading_path="", text="sample",
                  doc_version="1", effective_date="2020-01-01", review_by=None,
                  intents=[], content_hash="same")
    first = HybridIndex(HashingEmbedder(16))
    first.build([chunk])
    vector = [1.0] + [0.0] * 1023
    second = HybridIndex(TEIEmbedder("http://tei", model="bge-m3", client=httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, json=[vector])))) )
    result = second.build([chunk])
    assert result["re_embedded"] == 1
    assert second.embedder.id != first.embedder.id


def test_m1_falls_back_to_hashing_when_tei_down() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("offline"))))
    result = TEIEmbedder("http://tei", model="bge-m3", fallback=HashingEmbedder(16), client=client).embed(["query"])
    assert result.shape == (1, 16)
    assert np.isfinite(result).all()


def test_m1_cache_key_includes_embedder_id() -> None:
    embedder = HashingEmbedder(16)
    cache = SemanticCache(embedder)
    assert embedder.id in cache._ns("faq", "p1", "kb1", "en", "tenant", "web")


def test_m1_tei_client_handles_timeout() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("timeout"))))
    result = TEIEmbedder("http://tei", client=client).embed(["query"])
    assert result.shape[0] == 1
