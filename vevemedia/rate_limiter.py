"""Client-side rate limiting + retry logic for the Reddit Data API.

Reddit's free OAuth tier allows **100 requests / minute / client ID**. PRAW
already enforces this server-side hint, but we layer an additional
client-side token bucket so bursts never come close to the ceiling — this
is what the Responsible Builder Policy calls "not circumventing or
exceeding access limits."

We also wrap every API call in ``with_retry`` which:

  * honors ``Retry-After`` headers returned on HTTP 429 / 503
  * backs off exponentially on transient network errors
  * gives up after a bounded number of attempts so the process can die
    loudly instead of spinning forever.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, TypeVar

log = logging.getLogger(__name__)

T = TypeVar("T")

# Reddit's documented OAuth limit as of 2025.
REDDIT_OAUTH_LIMIT_PER_MIN = 100
# We intentionally stay below the ceiling.
DEFAULT_SAFE_REQUESTS_PER_MIN = 60


@dataclass
class TokenBucket:
    """A minimal thread-safe token bucket."""

    rate_per_sec: float
    capacity: float
    _tokens: float = 0.0
    _last_refill: float = 0.0
    _lock: threading.Lock = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        self._tokens = self.capacity
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self, tokens: float = 1.0) -> None:
        """Block until ``tokens`` are available, then consume them."""
        while True:
            with self._lock:
                now = time.monotonic()
                elapsed = now - self._last_refill
                self._tokens = min(self.capacity, self._tokens + elapsed * self.rate_per_sec)
                self._last_refill = now
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return
                needed = (tokens - self._tokens) / self.rate_per_sec
            # Release the lock while we sleep so other threads can also compute.
            time.sleep(max(needed, 0.01))


class RateLimiter:
    """A friendly wrapper around :class:`TokenBucket`."""

    def __init__(self, requests_per_minute: int = DEFAULT_SAFE_REQUESTS_PER_MIN) -> None:
        if requests_per_minute > REDDIT_OAUTH_LIMIT_PER_MIN:
            raise ValueError(
                f"requests_per_minute={requests_per_minute} exceeds Reddit's documented "
                f"{REDDIT_OAUTH_LIMIT_PER_MIN} req/min cap — this would violate the "
                "Responsible Builder Policy."
            )
        rate = requests_per_minute / 60.0
        # Capacity == 1 second's worth of tokens — prevents any burst.
        self._bucket = TokenBucket(rate_per_sec=rate, capacity=max(1.0, rate))

    def wait(self) -> None:
        self._bucket.acquire(1.0)


# ---------------------------------------------------------------------------
# Retry-with-backoff wrapper.
# ---------------------------------------------------------------------------

# We import lazily inside the function so this module is still importable
# without prawcore installed (e.g. in unit tests).


def _is_rate_limit_error(exc: BaseException) -> tuple[bool, float | None]:
    """Return (is_rate_limit, retry_after_seconds_if_known)."""
    try:
        from prawcore.exceptions import TooManyRequests, ResponseException  # type: ignore
    except Exception:  # pragma: no cover
        TooManyRequests = ResponseException = ()  # type: ignore

    if isinstance(exc, TooManyRequests):
        retry_after = getattr(getattr(exc, "response", None), "headers", {}).get("retry-after")
        try:
            return True, float(retry_after) if retry_after is not None else None
        except (TypeError, ValueError):
            return True, None

    if isinstance(exc, ResponseException):
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (429, 503):
            retry_after = getattr(exc.response, "headers", {}).get("retry-after")
            try:
                return True, float(retry_after) if retry_after is not None else None
            except (TypeError, ValueError):
                return True, None

    # Fallback: match by class name so tests / stubs can simulate.
    name = type(exc).__name__
    if name in {"TooManyRequests", "RateLimitExceeded"}:
        return True, None

    return False, None


def with_retry(
    fn: Callable[..., T],
    *args: Any,
    max_attempts: int = 5,
    base_delay: float = 2.0,
    max_delay: float = 60.0,
    **kwargs: Any,
) -> T:
    """Call ``fn`` with exponential backoff on rate-limit / transient errors."""
    last_exc: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 — we re-raise below
            last_exc = exc
            is_rate_limit, retry_after = _is_rate_limit_error(exc)
            if attempt >= max_attempts:
                break

            if is_rate_limit:
                delay = retry_after if retry_after is not None else min(max_delay, base_delay * (2 ** (attempt - 1)))
                delay += random.uniform(0, 1.0)  # jitter
                log.warning(
                    "Rate-limited by Reddit (attempt %d/%d). Sleeping %.1fs before retry.",
                    attempt, max_attempts, delay,
                )
                time.sleep(delay)
                continue

            # For non-rate-limit errors retry only a couple of times.
            if attempt >= 3:
                break
            delay = min(max_delay, base_delay * (2 ** (attempt - 1))) + random.uniform(0, 1.0)
            log.warning("Transient error %s: %s — retrying in %.1fs", type(exc).__name__, exc, delay)
            time.sleep(delay)

    assert last_exc is not None
    raise last_exc
