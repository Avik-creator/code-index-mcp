"""Thin MCP tool bindings."""

import logging
from typing import Any

from mcp.server.fastmcp import Context

import mcp_server.app as app_module
from mcp_server.app import mcp
from mcp_server.concurrency import (
    CONCURRENCY_TIMEOUT_SECONDS,
    FIFOConcurrencyLimiter,
    MAX_CONCURRENT_REQUESTS,
    with_concurrency_limit,
)
from mcp_server.services import IndexTaskService, ServiceFactory

logger = logging.getLogger(__name__)
indexer = app_module.indexer
_task_service = IndexTaskService()
_limiter = FIFOConcurrencyLimiter(MAX_CONCURRENT_REQUESTS, CONCURRENCY_TIMEOUT_SECONDS)
limit_concurrency = with_concurrency_limit(_limiter, logger)


def _services(ctx: Context | None = None) -> ServiceFactory:
    """Build request-scoped services over the runtime indexer."""
    runtime_indexer = app_module.get_indexer(ctx) if ctx is not None else indexer
    return ServiceFactory(runtime_indexer, _task_service, lambda: _limiter.stats)


@mcp.tool()
@limit_concurrency
def index_repository(
    path: str,
    name: str = None,
    wait: bool = False,
    ctx: Context | None = None,
):
    """Index a repository for code search. Automatically watches for file changes and updates the index incrementally."""
    return _services(ctx).project().index_repository(path, name=name, wait=wait)


@mcp.tool()
@limit_concurrency
def search_code(
    query: str, repo_id: str = None, top_k: int = 10, ctx: Context | None = None
):
    """Search code using semantic embeddings. Best for natural language queries about code."""
    return _services(ctx).search().search_code(query, repo_id=repo_id, top_k=top_k)


@mcp.tool()
def find_symbol(name: str, repo_id: str = None, ctx: Context | None = None):
    """Find a symbol (function, class, etc.) by name across indexed repositories."""
    return _services(ctx).search().find_symbol(name, repo_id=repo_id)


@mcp.tool()
def find_references(symbol_id: int, ctx: Context | None = None):
    """Find all references to a symbol (where it's called, used, or imported)."""
    return _services(ctx).search().find_references(symbol_id)


@mcp.tool()
def get_call_graph(symbol_id: int, depth: int = 3, ctx: Context | None = None):
    """Get the call graph for a function showing what it calls and what calls it."""
    return _services(ctx).search().get_call_graph(symbol_id, depth)


@mcp.tool()
def get_dependencies(file_path: str, repo_id: str = None, ctx: Context | None = None):
    """Get dependencies (imports) for a file."""
    return _services(ctx).search().get_dependencies(file_path, repo_id=repo_id)


@mcp.tool()
def list_repositories(ctx: Context | None = None):
    """List all indexed repositories."""
    return _services(ctx).project().list_repositories()


@mcp.tool()
def delete_repository(repo_id: str, ctx: Context | None = None):
    """Delete a repository and all its indexed data."""
    return _services(ctx).project().delete_repository(repo_id)


@mcp.tool()
def get_file_context(file_path: str, repo_id: str = None, ctx: Context | None = None):
    """Get detailed context about a file including its symbols and chunks."""
    return (
        _services(ctx).code_intelligence().get_file_context(file_path, repo_id=repo_id)
    )


@mcp.tool()
@limit_concurrency
def get_file_summary(file_path: str, repo_id: str = None, ctx: Context | None = None):
    """Get a compact summary for one indexed file."""
    return (
        _services(ctx).code_intelligence().get_file_summary(file_path, repo_id=repo_id)
    )


@mcp.tool()
@limit_concurrency
def get_symbol_body(
    file_path: str,
    symbol_name: str,
    repo_id: str = None,
    ctx: Context | None = None,
):
    """Get the source body for one indexed symbol in a file."""
    return (
        _services(ctx)
        .code_intelligence()
        .get_symbol_body(file_path, symbol_name, repo_id=repo_id)
    )


@mcp.tool()
def get_file_watcher_status(ctx: Context | None = None) -> dict[str, Any]:
    """Get watcher status and queue/concurrency stats."""
    return _services(ctx).system().get_file_watcher_status()


@mcp.tool()
def configure_file_watcher(
    enabled: bool | None = None,
    debounce_ms: int | None = None,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Configure watcher behavior at runtime."""
    return (
        _services(ctx)
        .system()
        .configure_file_watcher(enabled=enabled, debounce_ms=debounce_ms)
    )


@mcp.tool()
def get_index_status(task_id: str | None = None) -> dict[str, Any]:
    """Get indexing task status for one task or all tasks."""
    return _task_service.get_status(task_id)


if __name__ == "__main__":
    mcp.run(transport="stdio")


def main() -> None:
    """Console-script entrypoint."""
    mcp.run(transport="stdio")
