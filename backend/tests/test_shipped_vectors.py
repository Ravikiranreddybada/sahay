"""The demo must not embed its documents when it starts: the free limit is smaller than the knowledge base."""

import httpx

from sahay.config import Settings
from sahay.rag.choose import dense_embedder
from sahay.rag.gemini_embed import GeminiEmbedder
from sahay.rag.index import HybridIndex
from sahay.tenancy.knowledge import build_indexes

MODEL = "gemini-embedding-2"


def test_every_document_has_a_shipped_vector(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    settings = Settings(data_dir=tmp_path, gemini_embedding_model=MODEL, tei_endpoint=None)
    embedder = dense_embedder(settings)
    assert isinstance(embedder, GeminiEmbedder)

    def no_network(request: httpx.Request) -> httpx.Response:
        raise AssertionError("a document was sent to Google: run python -m sahay.rag.ship_vectors")

    embedder._client = httpx.Client(transport=httpx.MockTransport(no_network))
    main = HybridIndex(embedder)  # built the same way the app builds them when it starts
    main.load_dir(settings.kb_dir)
    for index in [main, *build_indexes(settings.kb_dir, embedder).values()]:
        assert index.vectors.any(axis=1).all()
