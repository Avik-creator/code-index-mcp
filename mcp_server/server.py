"""MCP server implementation using FastMCP."""

import logging
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import wraps
from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from config import get_config
from indexer.indexer import CodeIndexer
from mcp_server.services import (
    CodeIntelligenceService,
    IndexTaskService,
    ProjectService,
    SearchService,
    SystemService,
)

MAX_CONCURRENT_REQUESTS = 3
CONCURRENCY_TIMEOUT_SECONDS = 60.0

config = get_config()
indexer = CodeIndexer(config)


@dataclass
class ServerContext:
    """Lifecycle-scoped server context."""

    indexer: CodeIndexer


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


_limiter = FIFOConcurrencyLimiter(MAX_CONCURRENT_REQUESTS, CONCURRENCY_TIMEOUT_SECONDS)
logger = logging.getLogger(__name__)
_task_service = IndexTaskService()


def with_concurrency_limit(func):
    """Limit concurrent tool executions with FIFO ordering."""

    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            _limiter.acquire()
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
            _limiter.release()

    return wrapper


@asynccontextmanager
async def server_lifespan(_server: FastMCP) -> AsyncIterator[ServerContext]:
    """Manage MCP server lifecycle."""
    context = ServerContext(indexer=indexer)
    try:
        yield context
    finally:
        context.indexer.shutdown()


mcp = FastMCP("code-indexer-mcp", lifespan=server_lifespan)


def _get_indexer(ctx: Context | None = None) -> CodeIndexer:
    """Resolve indexer from lifecycle context when available."""
    if ctx is not None:
        lifespan_context = getattr(ctx.request_context, "lifespan_context", None)
        if lifespan_context is not None and hasattr(lifespan_context, "indexer"):
            return lifespan_context.indexer
    return indexer


@mcp.tool()
@with_concurrency_limit
def index_repository(
    path: str,
    name: str = None,
    wait: bool = False,
    ctx: Context | None = None,
):
    """Index a repository for code search. Automatically watches for file changes and updates the index incrementally."""
    service = ProjectService(_get_indexer(ctx), _task_service)
    return service.index_repository(path, name=name, wait=wait)


@mcp.tool()
@with_concurrency_limit
def search_code(
    query: str, repo_id: str = None, top_k: int = 10, ctx: Context | None = None
):
    """Search code using semantic embeddings. Best for natural language queries about code."""
    service = SearchService(_get_indexer(ctx))
    return service.search_code(query, repo_id=repo_id, top_k=top_k)


@mcp.tool()
def find_symbol(name: str, repo_id: str = None, ctx: Context | None = None):
    """Find a symbol (function, class, etc.) by name across indexed repositories."""
    service = SearchService(_get_indexer(ctx))
    return service.find_symbol(name, repo_id=repo_id)


@mcp.tool()
def find_references(symbol_id: int, ctx: Context | None = None):
    """Find all references to a symbol (where it's called, used, or imported)."""
    service = SearchService(_get_indexer(ctx))
    return service.find_references(symbol_id)


@mcp.tool()
def get_call_graph(symbol_id: int, depth: int = 3, ctx: Context | None = None):
    """Get the call graph for a function showing what it calls and what calls it."""
    service = SearchService(_get_indexer(ctx))
    return service.get_call_graph(symbol_id, depth)


@mcp.tool()
def get_dependencies(file_path: str, repo_id: str = None, ctx: Context | None = None):
    """Get dependencies (imports) for a file."""
    service = SearchService(_get_indexer(ctx))
    return service.get_dependencies(file_path, repo_id=repo_id)


@mcp.tool()
def list_repositories(ctx: Context | None = None):
    """List all indexed repositories."""
    service = ProjectService(_get_indexer(ctx), _task_service)
    return service.list_repositories()


@mcp.tool()
def delete_repository(repo_id: str, ctx: Context | None = None):
    """Delete a repository and all its indexed data."""
    service = ProjectService(_get_indexer(ctx), _task_service)
    return service.delete_repository(repo_id)


@mcp.tool()
def get_file_context(file_path: str, repo_id: str = None, ctx: Context | None = None):
    """Get detailed context about a file including its symbols and chunks."""
    service = CodeIntelligenceService(_get_indexer(ctx))
    return service.get_file_context(file_path, repo_id=repo_id)


@mcp.tool()
@with_concurrency_limit
def get_file_summary(file_path: str, repo_id: str = None, ctx: Context | None = None):
    """Get a compact summary for one indexed file."""
    service = CodeIntelligenceService(_get_indexer(ctx))
    return service.get_file_summary(file_path, repo_id=repo_id)


@mcp.tool()
def get_file_watcher_status(ctx: Context | None = None) -> dict[str, Any]:
    """Get watcher status and queue/concurrency stats."""
    service = SystemService(_get_indexer(ctx), lambda: _limiter.stats)
    return service.get_file_watcher_status()


@mcp.tool()
def configure_file_watcher(
    enabled: bool | None = None,
    debounce_ms: int | None = None,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Configure watcher behavior at runtime."""
    service = SystemService(_get_indexer(ctx), lambda: _limiter.stats)
    return service.configure_file_watcher(enabled=enabled, debounce_ms=debounce_ms)


@mcp.tool()
def get_index_status(task_id: str | None = None) -> dict[str, Any]:
    """Get indexing task status for one task or all tasks."""
    return _task_service.get_status(task_id)


if __name__ == "__main__":
    mcp.run(transport="stdio")


def main() -> None:
    """Console-script entrypoint."""
    mcp.run(transport="stdio")
