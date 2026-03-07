"""MCP app bootstrap helpers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from mcp.server.fastmcp import Context, FastMCP

from config import get_config
from indexer.indexer import CodeIndexer


@dataclass
class ServerContext:
    """Lifecycle-scoped server context."""

    indexer: CodeIndexer


config = get_config()
indexer = CodeIndexer(config)


@asynccontextmanager
async def server_lifespan(_server: FastMCP) -> AsyncIterator[ServerContext]:
    """Manage MCP server lifecycle."""
    context = ServerContext(indexer=indexer)
    try:
        yield context
    finally:
        context.indexer.shutdown()


mcp = FastMCP("code-indexer-mcp", lifespan=server_lifespan)


def get_indexer(ctx: Context | None = None) -> CodeIndexer:
    """Resolve indexer from lifecycle context when available."""
    if ctx is not None:
        lifespan_context = getattr(ctx.request_context, "lifespan_context", None)
        if lifespan_context is not None and hasattr(lifespan_context, "indexer"):
            return lifespan_context.indexer
    return indexer
