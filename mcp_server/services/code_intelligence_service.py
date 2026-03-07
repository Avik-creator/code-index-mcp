"""Code intelligence/read APIs service."""

from pathlib import Path

from mcp_server.services.base import BaseService


MAX_SYMBOL_LINES = 150


class CodeIntelligenceService(BaseService):
    """Business logic for file-level intelligence tools."""

    def get_file_context(self, file_path: str, repo_id: str | None = None):
        """Return detailed file context including symbols/chunks."""
        file_row = self.get_indexed_file_or_error(file_path, repo_id)
        if isinstance(file_row, dict):
            return file_row
        resolved, file_info = file_row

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
        file_row = self.get_indexed_file_or_error(file_path, repo_id)
        if isinstance(file_row, dict):
            return file_row
        resolved, file_info = file_row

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

    def get_symbol_body(
        self, file_path: str, symbol_name: str, repo_id: str | None = None
    ):
        """Return the indexed source body for one symbol from a file."""
        file_row = self.get_indexed_file_or_error(file_path, repo_id)
        if isinstance(file_row, dict):
            return file_row
        _resolved, file_info = file_row

        symbols = self.indexer.db.get_symbols_by_file(file_info["id"])
        target = next(
            (symbol for symbol in symbols if symbol["name"] == symbol_name), None
        )
        if target is None:
            return {"error": f"Symbol not found: {symbol_name}"}

        code = target.get("full_content") or ""
        lines = code.splitlines()
        truncated = len(lines) > MAX_SYMBOL_LINES
        if truncated:
            code = "\n".join(lines[:MAX_SYMBOL_LINES])

        return {
            "status": "success",
            "truncated": truncated,
            "symbol_name": symbol_name,
            "type": target.get("symbol_type"),
            "file_path": file_path,
            "line": target.get("start_line"),
            "end_line": target.get("end_line"),
            "code": code,
            "signature": target.get("signature"),
            "docstring": self._extract_docstring(code, Path(file_path).suffix.lower()),
        }

    @staticmethod
    def _extract_docstring(code: str, suffix: str) -> str | None:
        """Extract a simple leading docstring/comment from symbol code."""
        if suffix == ".py":
            for line in code.splitlines()[1:4]:
                stripped = line.strip()
                for quote in ('"""', "'''"):
                    if stripped.startswith(quote) and stripped.endswith(quote):
                        return stripped[len(quote) : -len(quote)].strip()
        return None
