"""Opaque keyset cursors for list endpoints.

A cursor is the sort key of the last row of a page. The next page is "rows that sort after
this key", so a row inserted while an operator pages through cannot shift or repeat rows.
"""

from __future__ import annotations

import base64
import json
from typing import Any


class CursorError(ValueError):
    """The client sent a cursor this endpoint did not issue."""


def encode_cursor(*parts: Any) -> str:
    raw = json.dumps(list(parts), separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str, size: int) -> list[Any]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        parts = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise CursorError("invalid cursor") from exc
    if not isinstance(parts, list) or len(parts) != size or not all(isinstance(p, (str, int, float)) for p in parts):
        raise CursorError("invalid cursor")
    return parts
