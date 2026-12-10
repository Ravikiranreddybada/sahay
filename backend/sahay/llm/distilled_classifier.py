"""Dependency-free, confidence-gated intent classifier for offline distillation experiments."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any


class DistilledClassifier:
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    @classmethod
    def train(cls, examples: list[tuple[str, str]]) -> DistilledClassifier:
        labels: Counter[str] = Counter()
        terms: dict[str, Counter[str]] = {}
        vocabulary: set[str] = set()
        for text, label in examples:
            tokens = _tokens(text)
            labels[label] += 1
            terms.setdefault(label, Counter()).update(tokens)
            vocabulary.update(tokens)
        if not labels or not vocabulary:
            raise ValueError("training requires labeled text examples")
        return cls({"labels": dict(labels), "terms": {key: dict(value) for key, value in terms.items()},
                    "vocabulary": sorted(vocabulary)})

    def to_dict(self) -> dict[str, Any]:
        return self.data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DistilledClassifier:
        return cls(data)

    @classmethod
    def load(cls, path: Path) -> DistilledClassifier:
        return cls.from_dict(json.loads(path.read_text()))

    def predict(self, text: str) -> tuple[str, float]:
        labels = self.data["labels"]
        vocabulary = self.data["vocabulary"]
        tokens = _tokens(text)
        total_examples = sum(labels.values())
        scores: dict[str, float] = {}
        for label, count in labels.items():
            counts = self.data["terms"][label]
            denom = sum(counts.values()) + len(vocabulary)
            score = math.log(count / total_examples)
            score += sum(math.log((counts.get(token, 0) + 1) / denom) for token in tokens)
            scores[label] = score
        best = max(scores, key=lambda k: scores[k])
        max_score = scores[best]
        exp = {label: math.exp(score - max_score) for label, score in scores.items()}
        return best, exp[best] / sum(exp.values())


async def classify_or_fallback(model: Any, text: str, llm: Callable[[str], Awaitable[str]], *,
                               threshold: float = 0.9, emergency: bool = False) -> str:
    if emergency:
        return "emergency"
    intent, confidence = model.predict(text)
    return intent if confidence >= threshold else await llm(text)


def _tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold(), flags=re.UNICODE)
