from __future__ import annotations

import json
import logging

from sahay.obs.logging import ContextJsonFormatter, redact_exception, request_context


def test_se2_log_line_is_json_with_ids() -> None:
    formatter = ContextJsonFormatter()
    with request_context(request_id="req-1", thread_id="thread-1", trace_id="trace-1", user_hash="hash-1"):
        record = logging.LogRecord("test", logging.INFO, __file__, 1, "hello", (), None)
        row = json.loads(formatter.format(record))
    assert row["request_id"] == "req-1"
    assert row["thread_id"] == "thread-1"
    assert row["trace_id"] == "trace-1"
    assert row["user_hash"] == "hash-1"


def test_se2_no_message_body_in_logs() -> None:
    formatter = ContextJsonFormatter()
    with request_context(request_id="req", thread_id="t", trace_id="tr", user_hash="u"):
        record = logging.LogRecord("test", logging.INFO, __file__, 1, "request completed", (), None)
        record.message_body = "patient says chest pain"
        result = formatter.format(record)
    assert "patient says chest pain" not in result


def test_se2_traceparent_reaches_mcp_server() -> None:
    from sahay.mcp_servers.hub import trace_headers

    assert trace_headers("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01") == {
        "traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    }
    assert trace_headers("invalid") == {}


def test_se2_exception_text_is_redacted() -> None:
    text = redact_exception("failed for 9876543210 at ravi@example.com: patient Asha")
    assert "9876543210" not in text
    assert "ravi@example.com" not in text
    assert "Asha" not in text
