"""Shared helpers for MCP services."""


class BaseService:
    """Common repo/file resolution helpers."""

    def __init__(self, runtime_indexer):
        self.indexer = runtime_indexer

    def resolve_repo_or_error(self, repo_id: str | None):
        """Resolve repo identifier or return MCP-shaped error."""
        if not repo_id:
            return None
        resolved = self.indexer.resolve_repo_id(repo_id)
        if resolved is None:
            return {"error": f"Repository not found: {repo_id}"}
        return resolved

    def get_indexed_file_or_error(self, file_path: str, repo_id: str | None = None):
        """Resolve repo and indexed file row or return MCP-shaped error."""
        resolved = self.resolve_repo_or_error(repo_id)
        if isinstance(resolved, dict):
            return resolved
        file_info = self.indexer.db.get_file(resolved, file_path)
        if not file_info:
            return {"error": "File not found"}
        return resolved, file_info
