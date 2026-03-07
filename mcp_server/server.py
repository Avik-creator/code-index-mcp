"""MCP server implementation using FastMCP."""

import logging
import threading
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from config import get_config
from indexer.indexer import CodeIndexer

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
_index_tasks_lock = threading.Lock()
_index_tasks: dict[str, dict[str, Any]] = {}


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
    runtime_indexer = _get_indexer(ctx)
    path_obj = Path(path)
    if not path_obj.exists():
        return {"error": f"Path does not exist: {path}"}
    if wait:
        stats = runtime_indexer.index_repo(path_obj, name)
        return {"status": "completed", "stats": stats}

    task_id = uuid.uuid4().hex
    task_name = name or path_obj.name
    with _index_tasks_lock:
        _index_tasks[task_id] = {
            "task_id": task_id,
            "status": "running",
            "path": str(path_obj),
            "name": task_name,
            "started_at": time.time(),
            "stats": None,
            "error": None,
        }

    def _run_index_task() -> None:
        try:
            stats = runtime_indexer.index_repo(path_obj, task_name)
            with _index_tasks_lock:
                _index_tasks[task_id]["status"] = "completed"
                _index_tasks[task_id]["stats"] = stats
                _index_tasks[task_id]["completed_at"] = time.time()
        except Exception as exc:  # pylint: disable=broad-except
            with _index_tasks_lock:
                _index_tasks[task_id]["status"] = "failed"
                _index_tasks[task_id]["error"] = str(exc)
                _index_tasks[task_id]["completed_at"] = time.time()

    thread = threading.Thread(target=_run_index_task, daemon=True)
    thread.start()
    return {
        "status": "started",
        "task_id": task_id,
        "path": str(path_obj),
        "name": task_name,
    }


@mcp.tool()
@with_concurrency_limit
def search_code(
    query: str, repo_id: str = None, top_k: int = 10, ctx: Context | None = None
):
    """Search code using semantic embeddings. Best for natural language queries about code."""
    runtime_indexer = _get_indexer(ctx)
    resolved_repo_id = runtime_indexer.resolve_repo_id(repo_id) if repo_id else None
    if repo_id and resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    results = runtime_indexer.search_code(query, resolved_repo_id, top_k)
    return {"query": query, "repo_id": resolved_repo_id, "results": results}


@mcp.tool()
def find_symbol(name: str, repo_id: str = None, ctx: Context | None = None):
    """Find a symbol (function, class, etc.) by name across indexed repositories."""
    runtime_indexer = _get_indexer(ctx)
    resolved_repo_id = runtime_indexer.resolve_repo_id(repo_id) if repo_id else None
    if repo_id and resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    symbols = runtime_indexer.find_symbol(name, resolved_repo_id)
    return {"name": name, "repo_id": resolved_repo_id, "symbols": symbols}


@mcp.tool()
def find_references(symbol_id: int, ctx: Context | None = None):
    """Find all references to a symbol (where it's called, used, or imported)."""
    refs = _get_indexer(ctx).get_references(symbol_id)
    return {"symbol_id": symbol_id, "references": refs}


@mcp.tool()
def get_call_graph(symbol_id: int, depth: int = 3, ctx: Context | None = None):
    """Get the call graph for a function showing what it calls and what calls it."""
    graph = _get_indexer(ctx).get_call_graph(symbol_id, depth)
    return {"symbol_id": symbol_id, "depth": depth, "graph": graph}


@mcp.tool()
def get_dependencies(file_path: str, repo_id: str = None, ctx: Context | None = None):
    """Get dependencies (imports) for a file."""
    runtime_indexer = _get_indexer(ctx)
    resolved_repo_id = runtime_indexer.resolve_repo_id(repo_id) if repo_id else None
    if repo_id and resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    imports = runtime_indexer.get_dependencies(file_path, resolved_repo_id)
    if imports is None:
        return {"error": "File not found"}
    return {"file": file_path, "dependencies": imports}


@mcp.tool()
def list_repositories(ctx: Context | None = None):
    """List all indexed repositories."""
    repos = _get_indexer(ctx).list_repos()
    return {"repositories": repos}


@mcp.tool()
def delete_repository(repo_id: str, ctx: Context | None = None):
    """Delete a repository and all its indexed data."""
    runtime_indexer = _get_indexer(ctx)
    resolved_repo_id = runtime_indexer.resolve_repo_id(repo_id)
    if resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    runtime_indexer.delete_repo(resolved_repo_id)
    return {"deleted": resolved_repo_id}


@mcp.tool()
def get_file_context(file_path: str, repo_id: str = None, ctx: Context | None = None):
    """Get detailed context about a file including its symbols and chunks."""
    runtime_indexer = _get_indexer(ctx)
    resolved_repo_id = runtime_indexer.resolve_repo_id(repo_id) if repo_id else None
    if repo_id and resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    file_info = runtime_indexer.db.get_file(resolved_repo_id, file_path)
    if not file_info:
        return {"error": "File not found"}

    symbols = runtime_indexer.db.get_symbols_by_file(file_info["id"])
    chunks = runtime_indexer.db.get_chunks_by_file(file_info["id"])

    return {
        "file": file_path,
        "language": file_info["language"],
        "symbols": symbols,
        "chunks": [
            {
                "start": c["start_line"],
                "end": c["end_line"],
                "preview": c["chunk_text"][:100],
            }
            for c in chunks
        ],
    }


@mcp.tool()
@with_concurrency_limit
def get_file_summary(file_path: str, repo_id: str = None, ctx: Context | None = None):
    """Get a compact summary for one indexed file."""
    runtime_indexer = _get_indexer(ctx)
    resolved_repo_id = runtime_indexer.resolve_repo_id(repo_id) if repo_id else None
    if repo_id and resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}

    file_info = runtime_indexer.db.get_file(resolved_repo_id, file_path)
    if not file_info:
        return {"error": "File not found"}

    symbols = runtime_indexer.db.get_symbols_by_file(file_info["id"])
    chunks = runtime_indexer.db.get_chunks_by_file(file_info["id"])
    dependencies = runtime_indexer.get_dependencies(file_path, resolved_repo_id) or []

    symbol_type_counts: dict[str, int] = {}
    for symbol in symbols:
        symbol_type = symbol.get("symbol_type", "unknown")
        symbol_type_counts[symbol_type] = symbol_type_counts.get(symbol_type, 0) + 1

    return {
        "file": file_path,
        "repo_id": resolved_repo_id,
        "language": file_info.get("language"),
        "size": file_info.get("size"),
        "indexed_at": file_info.get("indexed_at"),
        "counts": {
            "symbols": len(symbols),
            "chunks": len(chunks),
            "dependencies": len(dependencies),
            "symbol_types": symbol_type_counts,
        },
        "dependencies": dependencies,
    }


@mcp.tool()
def get_file_watcher_status(ctx: Context | None = None) -> dict[str, Any]:
    """Get watcher status and queue/concurrency stats."""
    runtime_indexer = _get_indexer(ctx)
    watched_repos = []
    for repo in runtime_indexer.db.list_repos():
        if repo["repo_id"] in runtime_indexer._watchers:
            watched_repos.append(
                {
                    "repo_id": repo["repo_id"],
                    "name": repo["name"],
                    "path": repo["path"],
                }
            )
    return {
        "watch_enabled": runtime_indexer.config.watch_enabled,
        "watch_debounce_ms": runtime_indexer.config.watch_debounce_ms,
        "active_watchers": len(runtime_indexer._watchers),
        "watched_repositories": watched_repos,
        "concurrency": _limiter.stats,
    }


@mcp.tool()
def configure_file_watcher(
    enabled: bool | None = None,
    debounce_ms: int | None = None,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Configure watcher behavior at runtime."""
    runtime_indexer = _get_indexer(ctx)

    if debounce_ms is not None:
        if debounce_ms <= 0:
            return {"error": "debounce_ms must be > 0"}
        runtime_indexer.config.watch_debounce_ms = debounce_ms

    if enabled is False:
        runtime_indexer.config.watch_enabled = False
        runtime_indexer.shutdown()
    elif enabled is True:
        runtime_indexer.config.watch_enabled = True
        for repo in runtime_indexer.db.list_repos():
            repo_path = Path(repo["path"])
            if repo_path.exists():
                runtime_indexer._start_watcher(repo["repo_id"], repo_path)

    return get_file_watcher_status(ctx)


@mcp.tool()
def get_index_status(task_id: str | None = None) -> dict[str, Any]:
    """Get indexing task status for one task or all tasks."""
    with _index_tasks_lock:
        if task_id is None:
            return {"tasks": list(_index_tasks.values())}
        task = _index_tasks.get(task_id)
        if task is None:
            return {"error": f"Task not found: {task_id}"}
        return task


if __name__ == "__main__":
    mcp.run(transport="stdio")


def main() -> None:
    """Console-script entrypoint."""
    mcp.run(transport="stdio")
