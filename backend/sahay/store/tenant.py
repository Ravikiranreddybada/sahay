"""Which client organisation the current work belongs to.

A live deployment locks its tables by organisation (see ``store/lock.py``). This module holds the
value that opens the lock. The database pool sends it at the start of each transaction, so no query
has to remember it. Work that sets nothing sees no client rows at all.

The public demo never sets a scope: its database has no lock and its visitors are already separate.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

EVERY = "*"  # for named maintenance work only: retention, the message worker, finding a person at sign-in
_org: ContextVar[str | None] = ContextVar("sahay_org", default=None)


def current_org() -> str | None:
    return _org.get()


def enter_org(org_id: str) -> None:
    """Set the organisation for the rest of this request. The value ends with the request's task."""
    if not org_id or org_id == EVERY:
        raise ValueError("a request belongs to one organisation")
    _org.set(org_id)


@contextmanager
def org_scope(org_id: str | None) -> Iterator[None]:
    token = _org.set(org_id)
    try:
        yield
    finally:
        _org.reset(token)


@contextmanager
def every_org() -> Iterator[None]:
    with org_scope(EVERY):
        yield
