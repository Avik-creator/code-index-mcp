"""Code intelligence/read APIs service."""


class CodeIntelligenceService:
    """Business logic for file-level intelligence tools."""

    def __init__(self, runtime_indexer):
        self.indexer = runtime_indexer

    def _resolve_repo_or_error(self, repo_id: str | None):
        if not repo_id:
            return None
        resolved = self.indexer.resolve_repo_id(repo_id)
        if resolved is None:
            return {"error": f"Repository not found: {repo_id}"}
        return resolved

    def get_file_context(self, file_path: str, repo_id: str | None = None):
        """Return detailed file context including symbols/chunks."""
        resolved = self._resolve_repo_or_error(repo_id)
        if isinstance(resolved, dict):
            return resolved
        file_info = self.indexer.db.get_file(resolved, file_path)
        if not file_info:
            return {"error": "File not found"}

        symbols = self.indexer.db.get_symbols_by_file(file_info["id"])
        chunks = self.indexer.db.get_chunks_by_file(file_info["id"])
        return {
            "file": file_path,
            "language": file_info["language"],
            "symbols": symbols,
            "chunks": [
                {
                    "start": chunk["start_line"],
                    "end": chunk["end_line"],
                    "preview": chunk["chunk_text"][:100],
                }
                for chunk in chunks
            ],
        }

    def get_file_summary(self, file_path: str, repo_id: str | None = None):
        """Return compact file summary."""
        resolved = self._resolve_repo_or_error(repo_id)
        if isinstance(resolved, dict):
            return resolved

        file_info = self.indexer.db.get_file(resolved, file_path)
        if not file_info:
            return {"error": "File not found"}

        symbols = self.indexer.db.get_symbols_by_file(file_info["id"])
        chunks = self.indexer.db.get_chunks_by_file(file_info["id"])
        dependencies = self.indexer.get_dependencies(file_path, resolved) or []

        symbol_type_counts: dict[str, int] = {}
        for symbol in symbols:
            symbol_type = symbol.get("symbol_type", "unknown")
            symbol_type_counts[symbol_type] = symbol_type_counts.get(symbol_type, 0) + 1

        return {
            "file": file_path,
            "repo_id": resolved,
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
