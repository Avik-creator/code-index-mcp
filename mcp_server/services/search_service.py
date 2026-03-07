"""Search and symbol intelligence service."""


class SearchService:
    """Business logic for search/symbol MCP tools."""

    def __init__(self, runtime_indexer):
        self.indexer = runtime_indexer

    def _resolve_repo_or_error(self, repo_id: str | None):
        if not repo_id:
            return None
        resolved = self.indexer.resolve_repo_id(repo_id)
        if resolved is None:
            return {"error": f"Repository not found: {repo_id}"}
        return resolved

    def search_code(self, query: str, repo_id: str | None = None, top_k: int = 10):
        """Search code with semantic/text fallback."""
        resolved = self._resolve_repo_or_error(repo_id)
        if isinstance(resolved, dict):
            return resolved
        results = self.indexer.search_code(query, resolved, top_k)
        return {"query": query, "repo_id": resolved, "results": results}

    def find_symbol(self, name: str, repo_id: str | None = None):
        """Find symbols by name."""
        resolved = self._resolve_repo_or_error(repo_id)
        if isinstance(resolved, dict):
            return resolved
        symbols = self.indexer.find_symbol(name, resolved)
        return {"name": name, "repo_id": resolved, "symbols": symbols}

    def find_references(self, symbol_id: int):
        """Get references to/from a symbol."""
        return {
            "symbol_id": symbol_id,
            "references": self.indexer.get_references(symbol_id),
        }

    def get_call_graph(self, symbol_id: int, depth: int = 3):
        """Get call graph for a symbol."""
        graph = self.indexer.get_call_graph(symbol_id, depth)
        return {"symbol_id": symbol_id, "depth": depth, "graph": graph}

    def get_dependencies(self, file_path: str, repo_id: str | None = None):
        """Get file dependencies/imports."""
        resolved = self._resolve_repo_or_error(repo_id)
        if isinstance(resolved, dict):
            return resolved
        imports = self.indexer.get_dependencies(file_path, resolved)
        if imports is None:
            return {"error": "File not found"}
        return {"file": file_path, "dependencies": imports}
