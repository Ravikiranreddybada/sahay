"""Prometheus metrics. These feed the SLO alerts in docs/SYSTEM_DESIGN.md."""

import json
import logging
import time

from prometheus_client import Counter, Gauge, Histogram

REQUESTS = Counter("sahay_requests_total", "Chat turns", ["intent", "outcome"])
IN_FLIGHT = Gauge("sahay_inflight_turns", "Turns currently executing in this API task")
DEGRADATION_LEVEL = Gauge("sahay_degradation_level", "Current service degradation level (0-4)")
TRACE_QUEUE_DROPPED = Counter("sahay_trace_queue_dropped_total", "Oldest trace records dropped when the bounded queue is full")
TRACE_QUEUE_ERRORS = Counter("sahay_trace_queue_write_errors_total", "Trace batches that failed to persist")
USER_BUDGET_ALERTS = Counter("sahay_user_budget_alerts_total", "Per-user LLM budget 80 percent thresholds reached")
GLOBAL_IN_FLIGHT = Gauge("sahay_global_inflight_turns", "Last observed globally admitted turns")
OUTBOX_DEAD = Counter("sahay_outbox_dead_total", "Outbox messages that exhausted their delivery attempts")
WORKER_LOOP_ERRORS = Counter("sahay_worker_loop_errors_total", "Background worker iterations that raised", ["loop"])
ADMISSION = Counter("sahay_admission_total", "Turn admission decisions", ["result"])
LATENCY = Histogram(
    "sahay_turn_latency_seconds", "End-to-end turn latency", ["intent"],
    buckets=(0.1, 0.25, 0.5, 1, 2, 3, 5, 8, 13),
)


def inflight_emf_line(value: int, *, service: str = "api", now_ms: int | None = None) -> str:
    """Create a PHI-free CloudWatch Embedded Metric Format event."""
    return json.dumps({
        "_aws": {
            "Timestamp": int(time.time() * 1000) if now_ms is None else now_ms,
            "CloudWatchMetrics": [{
                "Namespace": "Sahay",
                "Dimensions": [["ServiceName"]],
                "Metrics": [{"Name": "InFlightTurnsPerTask", "Unit": "Count"}],
            }],
        },
        "ServiceName": service,
        "InFlightTurnsPerTask": value,
    }, separators=(",", ":"))


def set_inflight(value: int) -> None:
    IN_FLIGHT.set(value)
    logging.getLogger("sahay.metrics.emf").info(inflight_emf_line(value))
NODE_LATENCY = Histogram("sahay_node_latency_seconds", "Per graph node latency", ["node"])
LLM_TOKENS = Counter("sahay_llm_tokens_total", "LLM tokens", ["model", "direction"])
LLM_ERRORS = Counter("sahay_llm_errors_total", "LLM call failures", ["model", "kind"])
TOOL_CALLS = Counter("sahay_tool_calls_total", "MCP tool calls", ["server", "tool", "status"])
CACHE = Counter("sahay_semantic_cache_total", "Semantic cache lookups", ["result"])
CLIENT_REFUSED = Counter("sahay_client_refused_total", "Turns refused by a limit of one client", ["limit"])
OUTSIDE_ERRORS = Counter("sahay_outside_service_errors_total", "Failed requests to a client's own services", ["kind"])
GROUNDING = Counter("sahay_grounding_total", "Verifier verdicts", ["verdict"])
ESCALATIONS = Counter("sahay_escalations_total", "Emergency / human escalations", ["reason"])
URGENCY_CHECKS = Counter("sahay_urgency_checks_total", "Model checks for an emergency that the rules did not find", ["result"])
