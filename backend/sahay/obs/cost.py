"""Conversation cost calculation from recorded LLM spans and explicit model prices."""
from __future__ import annotations

from typing import Any

from ..llm.pricing import model_config


def conversation_cost(trace: dict[str, Any]) -> dict[str, Any]:
    prices = model_config()["models"]
    total = 0.0
    calls: list[dict[str, Any]] = []
    for span in trace.get("spans", []):
        if span.get("kind") != "llm":
            continue
        a = span.get("attributes", {})
        model, tokens_in, tokens_out = a.get("model", "offline"), int(a.get("tokens_in", 0)), int(a.get("tokens_out", 0))
        price = prices.get(model, prices["offline"])
        cached = bool(a.get("cache_hit", False))
        cost = 0.0 if cached else (tokens_in * price["input_usd_per_million"] + tokens_out * price["output_usd_per_million"]) / 1_000_000
        total += cost
        calls.append({"model": model, "tokens_in": tokens_in, "tokens_out": tokens_out, "cache_hit": cached, "cost_usd": round(cost, 8)})
    return {"trace_id": trace.get("trace_id"), "cost_usd": round(total, 8), "calls": calls,
            "note": "Computed from recorded tokens and configured model prices; provider billing may differ."}
