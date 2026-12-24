"""A small in-process rate limiter for the authentication endpoints.

It exists because password guessing against a local product is still password
guessing. The limiter is deliberately simple and honest about its limits: the
counters live in this process, so they reset when the process restarts and they
are not shared between several workers. That is enough for the single-process
local deployment this product runs in, and it is written down here rather than
implied.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

LOGIN_WINDOW_SECONDS = 300
LOGIN_MAX_ATTEMPTS = 10
RESET_AFTER_SUCCESS = True


@dataclass
class Attempts:
    stamps: list[float] = field(default_factory=list)


class RateLimiter:
    """A sliding window of attempts per key."""

    def __init__(self, *, window_seconds: int = LOGIN_WINDOW_SECONDS, limit: int = LOGIN_MAX_ATTEMPTS) -> None:
        self.window_seconds = window_seconds
        self.limit = limit
        self._attempts: dict[str, Attempts] = {}

    def _prune(self, key: str, now: float) -> Attempts:
        record = self._attempts.setdefault(key, Attempts())
        cutoff = now - self.window_seconds
        record.stamps = [stamp for stamp in record.stamps if stamp > cutoff]
        return record

    def blocked(self, key: str) -> bool:
        now = time.monotonic()
        record = self._prune(key, now)
        return len(record.stamps) >= self.limit

    def retry_after(self, key: str) -> int:
        now = time.monotonic()
        record = self._prune(key, now)
        if len(record.stamps) < self.limit:
            return 0
        oldest = min(record.stamps)
        return max(1, int(self.window_seconds - (now - oldest)))

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        record = self._prune(key, now)
        record.stamps.append(now)

    def reset(self, key: str) -> None:
        self._attempts.pop(key, None)

    def clear(self) -> None:
        self._attempts.clear()


login_limiter = RateLimiter()


def login_key(ip_address: str | None, email: str) -> str:
    return f"{(ip_address or 'unknown').strip()}::{email.strip().lower()}"
