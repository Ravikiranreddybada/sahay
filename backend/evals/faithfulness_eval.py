"""How well the judge separates faithful from unfaithful answers, next to the pattern checks alone.

    SAHAY_LLM_PROVIDER=vllm ... python -m evals.faithfulness_eval
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import yaml

from sahay.agent.judge import judge
from sahay.agent.verify import verify_draft
from sahay.config import get_settings
from sahay.llm.router import ModelRouter

PAIRS = Path(__file__).parent / "faithfulness.yaml"


def pattern_checks_pass(context: str, answer: str) -> bool:
    return verify_draft({"answer": answer + " [doc#s]", "citations": ["doc#s"]}, context, ["doc#s"], had_tools=False)["ok"]


async def run(verbose: bool = False) -> dict[str, Any]:
    router = ModelRouter(get_settings())
    pairs = yaml.safe_load(PAIRS.read_text())
    out: dict[str, Any] = {"pairs": len(pairs), "model": router._model_for("fast"), "wrong_caught_by_patterns": 0,
                           "wrong_caught_by_judge": 0, "faithful_rejected_by_judge": 0, "no_verdict": 0}
    for pair in pairs:
        for label in ("faithful", "wrong"):
            verdict = await judge(router, pair["context"], pair[label])
            if label == "wrong":
                out["wrong_caught_by_patterns"] += not pattern_checks_pass(pair["context"], pair[label])
            if verdict is None:
                out["no_verdict"] += 1
                continue
            if not verdict.supported:
                out["wrong_caught_by_judge" if label == "wrong" else "faithful_rejected_by_judge"] += 1
            if verbose and verdict.supported == (label == "wrong"):
                print(pair["id"], label, "->", verdict.model_dump())
    return out


if __name__ == "__main__":
    import sys

    print(json.dumps(asyncio.run(run("--verbose" in sys.argv)), indent=2))
