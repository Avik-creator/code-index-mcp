"""Concurrency helpers for MCP tools."""

import logging
import threading
import time
from functools import wraps

MAX_CONCURRENT_REQUESTS = 3
CONCURRENCY_TIMEOUT_SECONDS = 60.0


class FIFOConcurrencyLimiter:
    """FIFO queue-based concurrency limiter."""

    def __init__(self, max_concurrent: int, timeout: float = 60.0):
        self._max_concurrent = max_concurrent
        self._timeout = timeout
        self._lock = threading.Lock()
        self._condition = threading.Condition(self._lock)
        self._active_count = 0
        self._next_ticket = 0
        self._serving_ticket = 0

    def acquire(self, timeout: float | None = None) -> int:
        """Acquire a slot in FIFO order."""
        timeout = timeout or self._timeout
        with self._condition:
            my_ticket = self._next_ticket
            self._next_ticket += 1
            start = time.monotonic()
            while (
                self._serving_ticket != my_ticket
                or self._active_count >= self._max_concurrent
            ):
                remaining = timeout - (time.monotonic() - start)
                if remaining <= 0:
                    if self._serving_ticket == my_ticket:
                        self._serving_ticket += 1
                        self._condition.notify_all()
                    raise TimeoutError(
                        f"Queue timeout after {timeout:.1f}s (ticket {my_ticket})"
                    )
                self._condition.wait(timeout=min(remaining, 1.0))

            self._active_count += 1
            self._serving_ticket += 1
            self._condition.notify_all()
            return my_ticket

    def release(self) -> None:
        """Release one active slot."""
        with self._condition:
            self._active_count -= 1
            self._condition.notify_all()

    @property
    def stats(self) -> dict[str, int]:
        """Current limiter stats."""
        with self._lock:
            return {
                "active": self._active_count,
                "max_concurrent": self._max_concurrent,
                "queued": self._next_ticket - self._serving_ticket,
                "next_ticket": self._next_ticket,
                "serving_ticket": self._serving_ticket,
            }


def with_concurrency_limit(limiter: FIFOConcurrencyLimiter, logger: logging.Logger):
    """Build a decorator that limits concurrent tool executions."""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                limiter.acquire()
            except TimeoutError as exc:
                logger.warning("Queue timeout for %s: %s", func.__name__, exc)
                return {
                    "status": "error",
                    "error": "queue_timeout",
                    "message": f"Server busy. Please retry. ({exc})",
                }
            try:
                return func(*args, **kwargs)
            finally:
                limiter.release()

        return wrapper

    return decorator
