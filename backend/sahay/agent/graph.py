"""The LangGraph agent: which node runs after which (docs/03-architecture/agent-graph.md).

The nodes are in ``nodes/``. Each one is a function of (deps, state), so a test can call it without the graph.
"""

from __future__ import annotations

import functools
import time
from collections.abc import Awaitable, Callable
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphInterrupt
from langgraph.graph import END, START, StateGraph

from ..obs import metrics
from ..obs.tracing import span
from .deps import Deps, cache_tenant, load_prompts
from .nodes.act import confirm, plan_tools
from .nodes.close import finalize, handoff, smalltalk
from .nodes.evidence import retrieve
from .nodes.guard import emergency, guard_in
from .nodes.understand import classify
from .nodes.write import answer, verify
from .state import AgentState

__all__ = ["Deps", "build_graph", "cache_tenant", "load_prompts"]

Node = Callable[[AgentState], Awaitable[dict[str, Any]]]


def node(name: str, fn: Node) -> Any:
    """The same span and timing for every node."""
    async def wrapper(state: AgentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        with span(name, kind="node") as sp:
            try:
                out = await fn(state)
            except GraphInterrupt:
                sp.set(interrupted=True)
                raise
            sp.set(route=out.get("route"), **({"intent": out["intent"]} if "intent" in out else {}))
        metrics.NODE_LATENCY.labels(name).observe(time.perf_counter() - t0)
        return out
    return wrapper


def build_graph(deps: Deps, checkpointer: Any | None = None):
    _ = deps.classifier  # a broken classifier file stops the start, not the first message
    g = StateGraph(AgentState)
    for name, fn in [("guard_in", guard_in), ("emergency", emergency), ("classify", classify), ("plan_tools", plan_tools),
                     ("confirm", confirm), ("retrieve", retrieve), ("answer", answer), ("verify", verify),
                     ("handoff", handoff), ("smalltalk", smalltalk), ("finalize", finalize)]:
        g.add_node(name, node(name, functools.partial(fn, deps)))
    by_route = lambda st: st["route"]  # noqa: E731
    g.add_edge(START, "guard_in")
    g.add_conditional_edges("guard_in", by_route, {"emergency": "emergency", "classify": "classify",
                                                    "guardrail_refusal": "finalize",
                                                    "unsupported_language": "finalize"})
    g.add_conditional_edges("classify", by_route, {"handoff": "handoff", "smalltalk": "smalltalk", "plan_tools": "plan_tools", "retrieve": "retrieve", "finalize": "finalize"})
    g.add_conditional_edges("plan_tools", by_route, {"plan_tools": "plan_tools", "confirm": "confirm", "retrieve": "retrieve", "finalize": "finalize"})
    g.add_conditional_edges("confirm", by_route, {"retrieve": "retrieve", "finalize": "finalize"})
    g.add_conditional_edges("retrieve", by_route, {"answer": "answer", "verify": "verify", "finalize": "finalize"})
    g.add_conditional_edges("answer", by_route, {"verify": "verify", "retrieve": "retrieve"})
    g.add_conditional_edges("verify", by_route, {"answer": "answer", "finalize": "finalize"})
    for n in ("emergency", "handoff", "smalltalk"):
        g.add_edge(n, "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())
