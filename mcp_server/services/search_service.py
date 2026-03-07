"""Search and symbol intelligence service."""

from mcp_server.services.base import BaseService


class SearchService(BaseService):
    """Business logic for search/symbol MCP tools."""

    def search_code(self, query: str, repo_id: str | None = None, top_k: int = 10):
        """Search code with semantic/text fallback."""
        resolved = self.resolve_repo_or_error(repo_id)
        if isinstance(resolved, dict):
            return resolved
        results = self.indexer.search_code(query, resolved, top_k)
        return {"query": query, "repo_id": resolved, "results": results}

    def find_symbol(self, name: str, repo_id: str | None = None):
        """Find symbols by name."""
        resolved = self.resolve_repo_or_error(repo_id)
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
        file_row = self.get_indexed_file_or_error(file_path, repo_id)
        if isinstance(file_row, dict):
            return file_row
        resolved, _file_info = file_row
        imports = self.indexer.get_dependencies(file_path, resolved)
        if imports is None:
            return {"error": "File not found"}
        return {"file": file_path, "dependencies": imports}
