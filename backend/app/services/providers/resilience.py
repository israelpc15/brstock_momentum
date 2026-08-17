"""Rate limiter and circuit breaker for constrained sources."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class RateLimiter:
    min_interval_seconds: float
    _last: float = 0.0

    def wait(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        elapsed = time.monotonic() - self._last
        remaining = self.min_interval_seconds - elapsed
        if remaining > 0:
            time.sleep(remaining)
        self._last = time.monotonic()

    def allow_now(self) -> bool:
        if self.min_interval_seconds <= 0:
            return True
        return (time.monotonic() - self._last) >= self.min_interval_seconds

    def mark(self) -> None:
        self._last = time.monotonic()


@dataclass
class CircuitBreaker:
    failure_threshold: int
    cooldown_seconds: float
    failures: int = 0
    open_until: float = 0.0
    half_open: bool = False

    def allow(self) -> bool:
        now = time.monotonic()
        if now < self.open_until:
            return False
        if self.open_until and now >= self.open_until:
            self.half_open = True
        return True

    def record_success(self) -> None:
        self.failures = 0
        self.open_until = 0.0
        self.half_open = False

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.open_until = time.monotonic() + self.cooldown_seconds
            self.half_open = False
