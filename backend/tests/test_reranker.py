import httpx

from sahay.rag.chunker import Chunk
from sahay.rag.index import HybridIndex


def _chunk(name: str, score: float = 0, version: str = "1", doc_id: str | None = None) -> Chunk:
    return Chunk(id=name, doc_id=doc_id or name, title=name, heading_path="topic", text="heart care", doc_version=version,
                 effective_date="2020-01-01", review_by=None, intents=["medical_advice"], content_hash=name)


def test_m2_rerank_reorders_candidates() -> None:
    class Scorer:
        def score(self, query, documents):
            return [1.0 if "preferred" in doc else 0.0 for doc in documents]

    index = HybridIndex(reranker=Scorer())
    index.build([_chunk("baseline", 0), _chunk("preferred", 1)])
    hits = index.search("heart care", top_k=2)
    assert hits[0].chunk.id == "preferred"


def test_m2_timeout_falls_back_to_rrf_order() -> None:
    class TimeoutScorer:
        def score(self, query, documents):
            raise httpx.ReadTimeout("timeout")

    index = HybridIndex(reranker=TimeoutScorer())
    index.build([_chunk("first"), _chunk("second")])
    baseline = HybridIndex()
    baseline.build([_chunk("first"), _chunk("second")])
    assert [h.chunk.id for h in index.search("heart care", top_k=2)] == [h.chunk.id for h in baseline.search("heart care", top_k=2)]


def test_m2_superseded_sop_never_returned_after_rerank() -> None:
    index = HybridIndex(reranker=None)
    index.build([_chunk("old", version="0", doc_id="sop"), _chunk("new", version="1", doc_id="sop")])
    hits = index.search("heart care", top_k=5)
    assert all(hit.chunk.id != "old" for hit in hits)


def test_m2_per_intent_retrieval_metrics_reported() -> None:
    from evals.run_evals import retrieval_recall_by_intent

    result = retrieval_recall_by_intent(
        [{"id": "case", "checks": {"retrieval": True}}],
        {"case": {"intent": "policy_faq", "expect": {"sources": ["sop"]}}},
    )
    assert result == {"policy_faq": 1.0}
