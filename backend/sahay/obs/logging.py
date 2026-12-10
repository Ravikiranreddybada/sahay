"""JSON logging context that deliberately excludes request bodies and raw identifiers."""

from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager

_context: contextvars.ContextVar[dict[str, str]] = contextvars.ContextVar("sahay_log_context", default={})  # noqa: B039 - copied, never mutated
_PHONE = re.compile(r"(?<!\w)\+?\d[\d .()-]{7,}\d(?!\w)")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_NAME = re.compile(r"\b(?:patient|member|user)\s+[A-Z][a-z]{1,30}\b", re.I)


def redact_exception(value: str) -> str:
    """Remove common direct identifiers before exception text can reach a log."""
    value = _PHONE.sub("[PHONE]", value)
    value = _EMAIL.sub("[EMAIL]", value)
    return _NAME.sub("[PERSON]", value)


def user_hash(user_id: str) -> str:
    return hashlib.sha256(user_id.encode()).hexdigest()[:16]


def set_context(**values: str) -> None:
    current = dict(_context.get())
    current.update({k: v for k, v in values.items() if v})
    _context.set(current)


@contextmanager
def request_context(**values: str) -> Iterator[None]:
    token = _context.set({k: v for k, v in values.items() if v})
    try:
        yield
    finally:
        _context.reset(token)


class ContextJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        row: dict[str, object] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "event": redact_exception(record.getMessage()),
        }
        row.update(_context.get())
        if record.exc_info:
            row["exception_class"] = record.exc_info[0].__name__ if record.exc_info[0] else "Exception"
            row["exception"] = redact_exception(str(record.exc_info[1]))
        return json.dumps(row, ensure_ascii=False, separators=(",", ":"))


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(ContextJsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
