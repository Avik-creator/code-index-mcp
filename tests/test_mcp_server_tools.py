"""Tests for selected MCP tool functions."""

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from config import Config
from indexer.hashing import generate_repo_id
from indexer.indexer import CodeIndexer
import mcp_server.server as server_module


@contextmanager
def _build_indexed_repo(
    source: dict[str, str], repo_name: str
) -> Iterator[tuple[tempfile.TemporaryDirectory, Path, str]]:
    """Create and index a temporary repo for MCP tool tests."""
    tmpdir = tempfile.TemporaryDirectory()
    root = Path(tmpdir.name)
    repo = root / "repo"
    repo.mkdir()
    for rel_path, content in source.items():
        target = repo / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

    config = Config(
        db_path=root / "meta.db",
        vector_store_path=root / "vectors",
        watch_enabled=False,
    )
    indexer = CodeIndexer(config)
    indexer.index_repo(repo, repo_name)
    repo_id = generate_repo_id(repo)
    server_module.indexer = indexer
    try:
        yield tmpdir, repo, repo_id
    finally:
        tmpdir.cleanup()


def test_get_file_summary_returns_counts_and_dependencies():
    """get_file_summary should include symbol/chunk/dependency counts."""
    with _build_indexed_repo(
        {
            "main.py": (
                "import os\nfrom pathlib import Path\n\n"
                "def run():\n"
                "    return Path(os.getcwd())\n"
            )
        },
        "tool-summary-repo",
    ) as state:
        _tmpdir, repo, repo_id = state
        target = repo / "main.py"

        result = server_module.get_file_summary(str(target), repo_id=repo_id, ctx=None)

        assert "error" not in result
        assert result["counts"]["symbols"] >= 1
        assert result["counts"]["chunks"] >= 1
        assert result["counts"]["dependencies"] >= 1
        dep_names = {dep["name"] for dep in result["dependencies"]}
        assert "os" in dep_names


def test_get_file_summary_returns_error_when_file_missing():
    """get_file_summary should fail cleanly for unknown files."""
    with _build_indexed_repo(
        {"main.py": "def run():\n    return 1\n"},
        "tool-summary-repo",
    ) as state:
        _tmpdir, repo, repo_id = state

        result = server_module.get_file_summary(
            str(repo / "missing.py"), repo_id=repo_id, ctx=None
        )
        assert result == {"error": "File not found"}


def test_get_symbol_body_returns_symbol_code_and_docstring():
    """get_symbol_body should return indexed symbol code."""
    with _build_indexed_repo(
        {
            "main.py": (
                "def run():\n"
                '    """Execute the main flow."""\n'
                "    value = 1\n"
                "    return value\n"
            )
        },
        "tool-body-repo",
    ) as state:
        _tmpdir, repo, repo_id = state

        result = server_module.get_symbol_body(
            str(repo / "main.py"),
            "run",
            repo_id=repo_id,
            ctx=None,
        )

        assert result["status"] == "success"
        assert "return value" in result["code"]
        assert result["docstring"] == "Execute the main flow."


def test_get_symbol_body_returns_error_when_symbol_missing():
    """get_symbol_body should fail cleanly for unknown symbols."""
    with _build_indexed_repo(
        {"main.py": "def run():\n    return 1\n"},
        "tool-body-repo",
    ) as state:
        _tmpdir, repo, repo_id = state

        result = server_module.get_symbol_body(
            str(repo / "main.py"),
            "missing_symbol",
            repo_id=repo_id,
            ctx=None,
        )

        assert result == {"error": "Symbol not found: missing_symbol"}
