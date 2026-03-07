"""Tests for indexer file filtering behavior."""

from pathlib import Path

import pytest

from config import Config
from indexer.indexer import CodeIndexer


@pytest.fixture
def indexer_with_config(tmp_path):
    """Create indexer with exclusion-heavy config."""
    config = Config(
        db_path=tmp_path / "db",
        vector_store_path=tmp_path / "vectors",
        excluded_patterns=[".git", "node_modules", "__pycache__", "test"],
    )
    return CodeIndexer(config)


def test_exclude_git(indexer_with_config):
    """Test .git directory is excluded."""
    assert indexer_with_config.file_processor.should_exclude(Path(".git/config"))


def test_exclude_node_modules(indexer_with_config):
    """Test node_modules is excluded."""
    assert indexer_with_config.file_processor.should_exclude(
        Path("project/node_modules/pkg")
    )


def test_exclude_pycache(indexer_with_config):
    """Test __pycache__ is excluded."""
    assert indexer_with_config.file_processor.should_exclude(
        Path("pkg/__pycache__/module.pyc")
    )


def test_include_source(indexer_with_config):
    """Test source files are included."""
    assert not indexer_with_config.file_processor.should_exclude(Path("src/main.py"))
    assert not indexer_with_config.file_processor.should_exclude(Path("lib/utils.go"))
