"""MCP server implementation using FastMCP."""

from pathlib import Path

from mcp.server.fastmcp import FastMCP

from config import get_config
from indexer.indexer import CodeIndexer

mcp = FastMCP("code-indexer-mcp")

config = get_config()
indexer = CodeIndexer(config)


@mcp.tool()
def index_repository(path: str, name: str = None):
    """Index a repository for code search. Automatically watches for file changes and updates the index incrementally."""
    path_obj = Path(path)
    if not path_obj.exists():
        return {"error": f"Path does not exist: {path}"}
    stats = indexer.index_repo(path_obj, name)
    return stats


@mcp.tool()
def search_code(query: str, repo_id: str = None, top_k: int = 10):
    """Search code using semantic embeddings. Best for natural language queries about code."""
    resolved_repo_id = indexer.resolve_repo_id(repo_id) if repo_id else None
    if repo_id and resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    results = indexer.search_semantic(query, resolved_repo_id, top_k)
    return {"query": query, "repo_id": resolved_repo_id, "results": results}


@mcp.tool()
def find_symbol(name: str, repo_id: str = None):
    """Find a symbol (function, class, etc.) by name across indexed repositories."""
    resolved_repo_id = indexer.resolve_repo_id(repo_id) if repo_id else None
    if repo_id and resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    symbols = indexer.find_symbol(name, resolved_repo_id)
    return {"name": name, "repo_id": resolved_repo_id, "symbols": symbols}


@mcp.tool()
def find_references(symbol_id: int):
    """Find all references to a symbol (where it's called, used, or imported)."""
    refs = indexer.get_references(symbol_id)
    return {"symbol_id": symbol_id, "references": refs}


@mcp.tool()
def get_call_graph(symbol_id: int, depth: int = 3):
    """Get the call graph for a function showing what it calls and what calls it."""
    graph = indexer.get_call_graph(symbol_id, depth)
    return {"symbol_id": symbol_id, "depth": depth, "graph": graph}


@mcp.tool()
def get_dependencies(file_path: str, repo_id: str = None):
    """Get dependencies (imports) for a file."""
    resolved_repo_id = indexer.resolve_repo_id(repo_id) if repo_id else None
    if repo_id and resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    file_info = indexer.db.get_file(resolved_repo_id, file_path)
    if not file_info:
        return {"error": "File not found"}

    symbols = indexer.db.get_symbols_by_file(file_info["id"])
    imports = [s for s in symbols if s["symbol_type"] == "import"]

    return {"file": file_path, "dependencies": imports}


@mcp.tool()
def list_repositories():
    """List all indexed repositories."""
    repos = indexer.list_repos()
    return {"repositories": repos}


@mcp.tool()
def delete_repository(repo_id: str):
    """Delete a repository and all its indexed data."""
    resolved_repo_id = indexer.resolve_repo_id(repo_id)
    if resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    indexer.delete_repo(resolved_repo_id)
    return {"deleted": resolved_repo_id}


@mcp.tool()
def get_file_context(file_path: str, repo_id: str = None):
    """Get detailed context about a file including its symbols and chunks."""
    resolved_repo_id = indexer.resolve_repo_id(repo_id) if repo_id else None
    if repo_id and resolved_repo_id is None:
        return {"error": f"Repository not found: {repo_id}"}
    file_info = indexer.db.get_file(resolved_repo_id, file_path)
    if not file_info:
        return {"error": "File not found"}

    symbols = indexer.db.get_symbols_by_file(file_info["id"])
    chunks = indexer.db.get_chunks_by_file(file_info["id"])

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


if __name__ == "__main__":
    mcp.run(transport="stdio")
