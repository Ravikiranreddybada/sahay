"""Score retrieval alone on the labelled questions in retrieval_bench.yaml.

    python -m evals.retrieval_benchmark                       # whatever the settings configure
    SAHAY_TEI_ENDPOINT=... SAHAY_RERANKER_ENDPOINT=... python -m evals.retrieval_benchmark
    GEMINI_API_KEY=... SAHAY_GEMINI_EMBEDDING_MODEL=gemini-embedding-2 python -m evals.retrieval_benchmark

Refuses to report a score when the configured embedder or reranker did not actually answer:
the app falls back quietly, and a quiet fallback must not be published as a neural result.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import yaml

from sahay.config import get_settings
from sahay.rag.choose import dense_embedder
from sahay.rag.index import HybridIndex
from sahay.rag.rerank import TEIReranker

HERE = Path(__file__).parent


class Counting:
    def __init__(self, inner: Any) -> None:
        self.inner, self.calls, self.failures = inner, 0, 0

    def score(self, query: str, documents: list[str]) -> list[float]:
        self.calls += 1
        try:
            return self.inner.score(query, documents)
        except Exception:
            self.failures += 1
            raise


def build(kb_dir: Path) -> tuple[HybridIndex, Counting | None]:
    s = get_settings()
    reranker = Counting(TEIReranker(s.reranker_endpoint, timeout_s=120)) if s.reranker_endpoint else None
    embedder = dense_embedder(s, timeout_s=120, batch_timeout_s=600)
    index = HybridIndex(embedder, reranker=reranker)
    index.load_dir(kb_dir)
    if embedder and not index.vectors.any(axis=1).all():
        raise SystemExit("the embedding server did not answer: no score")
    return index, reranker


def score(index: HybridIndex, cases: list[dict[str, Any]], pause_s: float = 0.0) -> tuple[dict[str, dict[str, float]], list[dict[str, Any]]]:
    unknown = {chunk for case in cases for chunk in case["expect"]} - {chunk.id for chunk in index.chunks}
    if unknown:
        raise SystemExit(f"labels point at chunks that do not exist: {sorted(unknown)}")
    rows = []
    for case in cases:
        time.sleep(pause_s)  # outside the measured time
        started = time.perf_counter()
        got = [hit.chunk.id for hit in index.search(case["q"], top_k=5)]
        rank = next((i + 1 for i, chunk in enumerate(got) if chunk in case["expect"]), 0)
        rows.append({"lang": case["lang"], "q": case["q"], "rank": rank, "ms": (time.perf_counter() - started) * 1000})
    table = {}
    for name in ["all", *sorted({r["lang"] for r in rows})]:
        part = [r for r in rows if name in ("all", r["lang"])]
        table[name] = {"n": len(part),
                       "recall@1": round(sum(r["rank"] == 1 for r in part) / len(part), 3),
                       "recall@5": round(sum(r["rank"] > 0 for r in part) / len(part), 3),
                       "mrr@5": round(sum(1 / r["rank"] for r in part if r["rank"]) / len(part), 3),
                       "median_ms": round(sorted(r["ms"] for r in part)[len(part) // 2], 1)}
    return table, rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", type=Path, default=get_settings().kb_dir)
    ap.add_argument("--misses", action="store_true", help="list the questions with no hit in the top 5")
    ap.add_argument("--per-minute", type=float, default=0, help="question limit of a hosted embedder; the free Gemini tier allows about 100")
    a = ap.parse_args()
    cases = yaml.safe_load((HERE / "retrieval_bench.yaml").read_text())
    index, reranker = build(a.kb)
    table, rows = score(index, cases, 60 / a.per_minute if a.per_minute else 0.0)
    if reranker and (reranker.failures or not reranker.calls):
        raise SystemExit(f"reranker failed {reranker.failures} of {reranker.calls} calls: no score")
    if getattr(index.embedder, "failures", 0):
        raise SystemExit(f"the hosted embedding failed for {index.embedder.failures} questions: no score")
    report = {"embedder": index.embedder.id, "reranker": get_settings().reranker_endpoint is not None,
              "chunks": len(index.chunks), "kb_version": index.kb_version, "results": table}
    print(json.dumps(report, indent=2))
    if a.misses:
        for row in rows:
            if not row["rank"]:
                print(f"miss [{row['lang']}] {row['q']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
