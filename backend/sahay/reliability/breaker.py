"""Circuit breaker. Closed -> (N consecutive failures) -> Open -> (reset timeout) -> Half-open.

At 1 lakh users a slow provider is worse than a down one: requests pile up, the worker
pool saturates and *every* intent fails, not just the ones that need the big model.
The breaker turns a slow failure into a fast one so the router can fall back.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field


@dataclass
class CircuitBreaker:
    name: str
    failure_threshold: int = 5
    reset_timeout_s: float = 30.0
    # Sliding-window options, off by default (None) so existing consecutive-count behavior is
    # unchanged unless a caller opts in.
    failure_rate_threshold: float | None = None  # e.g. 0.5 -> open if >=50% of the window failed
    slow_call_duration_s: float | None = None  # a call slower than this counts as "slow"
    slow_call_rate_threshold: float | None = None
    window_size: int = 20
    _failures: int = 0
    _opened_at: float | None = None
    _half_open_probe: bool = field(default=False)
    _window: deque = field(default_factory=deque)

    def __post_init__(self) -> None:
        self._window = deque(maxlen=self.window_size)

    def release_probe(self) -> None:
        """Release a half-open probe without recording a failure: for a cancelled call, which
        is neither success nor a real failure of the model, just an abandoned attempt."""
        self._half_open_probe = False

    def _window_trips(self) -> bool:
        if not self._window:
            return False
        n = len(self._window)
        if self.failure_rate_threshold is not None:
            fails = sum(1 for ok, _ in self._window if not ok)
            if fails / n >= self.failure_rate_threshold:
                return True
        if self.slow_call_rate_threshold is not None and self.slow_call_duration_s is not None:
            slow = sum(1 for _, dur in self._window if dur >= self.slow_call_duration_s)
            if slow / n >= self.slow_call_rate_threshold:
                return True
        return False

    @property
    def state(self) -> str:
        if self._opened_at is None:
            return "closed"
        if time.monotonic() - self._opened_at >= self.reset_timeout_s:
            return "half_open"
        return "open"

    def allow(self) -> bool:
        st = self.state
        if st == "closed":
            return True
        if st == "half_open" and not self._half_open_probe:
            self._half_open_probe = True  # let exactly one probe through
            return True
        return False

    def record_success(self, duration_s: float = 0.0) -> None:
        self._window.append((True, duration_s))
        self._failures = 0
        self._opened_at = None
        self._half_open_probe = False
        if self._window_trips():  # a success inside a window of mostly slow/failed calls
            self._opened_at = time.monotonic()

    def record_failure(self, duration_s: float = 0.0) -> None:
        self._window.append((False, duration_s))
        self._failures += 1
        self._half_open_probe = False
        if self._failures >= self.failure_threshold or self._opened_at is not None or self._window_trips():
            self._opened_at = time.monotonic()
