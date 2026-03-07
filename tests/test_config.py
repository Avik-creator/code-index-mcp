"""Tests for configuration module."""

import pytest
from pathlib import Path
import config as config_module
from config import Config, get_config


class TestConfig:
    """Test configuration defaults and behavior."""

    def test_default_values(self):
        """Test default configuration values."""
        config = Config()

        assert config.project_root == Path(__file__).parent.parent
        assert config.data_dir.name == "code-indexer"
        assert config.db_path == config.data_dir / "metadata.db"
        assert config.vector_store_path == config.data_dir / "vectors"
        assert config.embedding_model == "sentence-transformers/all-MiniLM-L6-v2"
        assert config.embedding_normalize is True
        assert config.embedding_batch_size == 32
        assert config.embedding_workers == 1
        assert config.file_queue_size == 256
        assert config.embedding_queue_size == 512
        assert config.vector_write_batch_size == 64
        assert config.chunk_size == 1000
        assert config.chunk_overlap == 300
        assert config.indexing_workers == 1
        assert config.max_file_size_bytes == 1_000_000
        assert config.skip_binary_files is True
        assert config.skip_generated_files is True
        assert config.watch_enabled is True
        assert config.watch_debounce_ms == 500

    def test_included_patterns_default(self):
        """Test default included patterns."""
        config = Config()

        assert "*.py" in config.included_patterns
        assert "*.js" in config.included_patterns
        assert "*.ts" in config.included_patterns
        assert "*.go" in config.included_patterns

    def test_excluded_patterns_default(self):
        """Test default excluded patterns."""
        config = Config()

        assert "node_modules" in config.excluded_patterns
        assert ".git" in config.excluded_patterns
        assert "__pycache__" in config.excluded_patterns
        assert ".next" in config.excluded_patterns
        assert ".wrangler" in config.excluded_patterns
        assert "package-lock.json" in config.excluded_patterns
        assert "bun.lock" in config.excluded_patterns

    def test_custom_included_patterns(self):
        """Test custom included patterns."""
        config = Config(included_patterns=["*.py", "*.rs"])

        assert config.included_patterns == ["*.py", "*.rs"]

    def test_custom_excluded_patterns(self):
        """Test custom excluded patterns."""
        config = Config(excluded_patterns=[".test"])

        assert config.excluded_patterns == [".test"]

    def test_data_dir_env_override(self, monkeypatch):
        """Environment should override default global data dir."""
        override = "/tmp/code-indexer-test-home"
        monkeypatch.setenv("CODE_INDEXER_DATA_DIR", override)

        config = Config()

        assert config.data_dir == Path(override)
        assert config.db_path == Path(override) / "metadata.db"
        assert config.vector_store_path == Path(override) / "vectors"

    def test_default_data_dir_linux(self, monkeypatch):
        """Linux default should use XDG data home or ~/.local/share."""
        monkeypatch.delenv("CODE_INDEXER_DATA_DIR", raising=False)
        monkeypatch.setattr(config_module.platform, "system", lambda: "Linux")
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)

        assert Config._default_data_dir() == Path.home() / ".local" / "share" / "code-indexer"

    def test_default_data_dir_macos(self, monkeypatch):
        """macOS default should use ~/Library/Application Support."""
        monkeypatch.delenv("CODE_INDEXER_DATA_DIR", raising=False)
        monkeypatch.setattr(config_module.platform, "system", lambda: "Darwin")

        assert Config._default_data_dir() == Path.home() / "Library" / "Application Support" / "code-indexer"

    def test_default_data_dir_windows(self, monkeypatch):
        """Windows default should use LOCALAPPDATA or APPDATA."""
        monkeypatch.delenv("CODE_INDEXER_DATA_DIR", raising=False)
        monkeypatch.setattr(config_module.platform, "system", lambda: "Windows")
        monkeypatch.setenv("LOCALAPPDATA", r"C:\\Users\\avik\\AppData\\Local")

        assert Config._default_data_dir() == Path(r"C:\\Users\\avik\\AppData\\Local") / "code-indexer"

    def test_get_config_singleton(self):
        """Test get_config returns singleton."""
        config1 = get_config()
        config2 = get_config()

        assert config1 is config2
