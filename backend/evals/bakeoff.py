"""Run comparable eval sets through the real agent for candidate model IDs."""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import tempfile
from pathlib import Path
from typing import Any

import yaml

from evals.run_evals import emergency_recall_by_language, run_case, run_counterfactual
from sahay.config import get_settings
from sahay.factory import build_agent

ROOT = Path(__file__).parent


async def _evaluate(candidate: str, *, offline: bool, max_cases: int | None) -> dict[str, Any]:
    settings = get_settings().model_copy(update={
        "llm_provider": "offline" if offline else get_settings().llm_provider,
        "model_fast": candidate,
        "model_smart": candidate,
        "gemini_model_fast": candidate,
        "gemini_model_smart": candidate,
    })
    sets: dict[str, Any] = {}
    async with build_agent(settings, data_dir=Path(tempfile.mkdtemp(prefix="sahay-bakeoff-"))) as agent:
        for set_name in ("golden", "heldout"):
            cases = yaml.safe_load((ROOT / f"{set_name}.yaml").read_text())
            if max_cases:
                cases = cases[:max_cases]
            latencies: list[float] = []
            costs: list[float] = []
            tokens = 0
            passed = 0
            emergency_hits = emergency_total = 0
            languages: dict[str, list[bool]] = {}
            for case in cases:
                result = await run_case(agent, case, verbose=False)
                latencies.append(result["latency_ms"])
                costs.append(result["cost_usd"])
                passed += int(result["pass"])
                if case.get("expect", {}).get("emergency") is True:
                    hit = bool(result["checks"].get("emergency"))
                    emergency_hits += int(hit)
                    emergency_total += 1
                    languages.setdefault(case.get("language", "unspecified"), []).append(hit)
                trace = agent.deps.traces.get(result.get("trace_id", ""))
                if trace:
                    tokens += sum(
                        int(span.get("attributes", {}).get("tokens_in", 0))
                        + int(span.get("attributes", {}).get("tokens_out", 0))
                        for span in trace.get("spans", [])
                    )
            ordered = sorted(latencies)
            sets[set_name] = {
                "cases": len(cases),
                "pass_rate": passed / len(cases) if cases else 1.0,
                "emergency_recall": emergency_hits / emergency_total if emergency_total else None,
                "emergency_recall_by_language": {k: sum(v) / len(v) for k, v in languages.items()},
                "latency_p50_ms": statistics.median(latencies) if latencies else 0,
                "latency_p95_ms": ordered[max(0, int(len(ordered) * 0.95) - 1)] if ordered else 0,
                "cost_usd": sum(costs),
                "tokens": tokens,
            }
        counterfactual = await run_counterfactual(agent)
    return {"candidate": candidate, "provider": agent.deps.router.mode, "sets": sets,
            "counterfactual_consistency": counterfactual["metrics"]["counterfactual_consistency"]}


def evaluate_candidate(candidate: str, *, offline: bool = False, max_cases: int | None = None,
                        output_dir: Path | None = None) -> dict[str, Any]:
    result = asyncio.run(_evaluate(candidate, offline=offline, max_cases=max_cases))
    destination = output_dir or ROOT / "reports" / "bakeoff"
    destination.mkdir(parents=True, exist_ok=True)
    (destination / f"{candidate}.json").write_text(json.dumps(result, indent=2))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", action="append", default=[])
    parser.add_argument("--offline", action="store_true", help="exercise the deterministic offline engine")
    parser.add_argument("--max-cases", type=int)
    args = parser.parse_args()
    candidates = args.candidate or ["candidate-a", "candidate-b", "candidate-c"]
    for candidate in candidates:
        print(json.dumps(evaluate_candidate(candidate, offline=args.offline, max_cases=args.max_cases), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
