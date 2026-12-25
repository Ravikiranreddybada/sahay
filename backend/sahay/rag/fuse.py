"""One result list from several searches of the same question.

The person's own words and the classifier's rewrite find different passages: the rewrite adds what an earlier turn
said, and the own words keep a term that the rewrite dropped. No extra model call is made for this.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from .index import Hit

RRF_K = 60


def variants(*texts: str) -> list[str]:
    """The different texts, in order. Case and spaces do not make a text different."""
    found: dict[str, str] = {}
    for text in texts:
        clean = " ".join(text.split())
        if clean:
            found.setdefault(clean.casefold(), clean)
    return list(found.values())


def fuse(results: Sequence[Sequence[Hit]], top_k: int) -> list[Hit]:
    """Reciprocal rank fusion. Each hit keeps its best own score, so the score floor means the same as for one search."""
    if len(results) == 1:
        return list(results[0][:top_k])
    points: dict[str, float] = {}
    best: dict[str, Hit] = {}
    for hits in results:
        for rank, hit in enumerate(hits):
            key = hit.chunk.id
            points[key] = points.get(key, 0.0) + 1 / (RRF_K + rank + 1)
            best[key] = hit if key not in best else replace(best[key], score=max(best[key].score, hit.score))
    return [best[key] for key in sorted(points, key=lambda k: -points[k])[:top_k]]
