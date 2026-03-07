"""Tests for selected MCP tool functions."""

import tempfile
from pathlib import Path

from config import Config
from indexer.indexer import CodeIndexer
import mcp_server.server as server_module


def test_get_file_summary_returns_counts_and_dependencies():
    """get_file_summary should include symbol/chunk/dependency counts."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        repo = root / "repo"
        repo.mkdir()
        target = repo / "main.py"
        target.write_text(
            "import os\nfrom pathlib import Path\n\n"
            "def run():\n"
            "    return Path(os.getcwd())\n"
        )

        config = Config(
            db_path=root / "meta.db",
            vector_store_path=root / "vectors",
            watch_enabled=False,
        )
        indexer = CodeIndexer(config)
        indexer.index_repo(repo, "tool-summary-repo")
        server_module.indexer = indexer

        result = server_module.get_file_summary(
            str(target), repo_id="tool-summary-repo", ctx=None
        )

        assert "error" not in result
        assert result["counts"]["symbols"] >= 1
        assert result["counts"]["chunks"] >= 1
        assert result["counts"]["dependencies"] >= 1
        dep_names = {dep["name"] for dep in result["dependencies"]}
        assert "os" in dep_names


def test_get_file_summary_returns_error_when_file_missing():
    """get_file_summary should fail cleanly for unknown files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        repo = root / "repo"
        repo.mkdir()
        (repo / "main.py").write_text("def run():\n    return 1\n")

        config = Config(
            db_path=root / "meta.db",
            vector_store_path=root / "vectors",
            watch_enabled=False,
        )
        indexer = CodeIndexer(config)
        indexer.index_repo(repo, "tool-summary-repo")
        server_module.indexer = indexer

        result = server_module.get_file_summary(
            str(repo / "missing.py"), repo_id="tool-summary-repo", ctx=None
        )
        assert result == {"error": "File not found"}
