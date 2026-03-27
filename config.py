```python
"""Configuration for the code indexer."""

import os
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional

@dataclass
class Config:
    """Main configuration for the code indexer."""

    # Project paths
    project_root: Path = Path(__file__).parent
    data_dir: Optional[Path] = None

    # Database
    db_path: Optional[Path] = None

    # Vector store
    vector_store_path: Optional[Path] = None

    # Indexing
    included_patterns: Optional[List[str]] = None
    excluded_patterns: Optional[List[str]] = None

    # Embedding model
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_normalize: bool = True
    embedding_batch_size: int = 32
    embedding_workers: int = 1
    file_queue_size: int = 256
    embedding_queue_size: int = 512
    vector_write_batch_size: int = 64
    chunk_size: int = 1000
    chunk_overlap: int = 300
    indexing_workers: int = 1
    max_file_size_bytes: int = 1_000_000
    skip_binary_files: bool = True
    skip_generated_files: bool = True

    # MCP server
    mcp_server_host: str = "localhost"
    mcp_server_port: int = 8765

    # File watching
    watch_enabled: bool = True
    watch_debounce_ms: int = 500

    @staticmethod
    def _default_data_dir() -> Path:
        """Resolve global data directory used across projects."""
        explicit = os.getenv("CODE_INDEXER_DATA_DIR")
        if explicit:
            return Path(explicit).expanduser()
        return Path.home() / ".code-indexer-mcp"

    def __post_init__(self):
        if not isinstance(self.project_root, Path):
            raise TypeError("project_root must be a Path")
        if self.data_dir is not None and not isinstance(self.data_dir, Path):
            raise TypeError("data_dir must be a Path or None")
        if self.db_path is not None and not isinstance(self.db_path, Path):
            raise TypeError("db_path must be a Path or None")
        if self.vector_store_path is not None and not isinstance(self.vector_store_path, Path):
            raise TypeError("vector_store_path must be a Path or None")
        if self.included_patterns is not None and not isinstance(self.included_patterns, list):
            raise TypeError("included_patterns must be a list or None")
        if self.excluded_patterns is not None and not isinstance(self.excluded_patterns, list):
            raise TypeError("excluded_patterns must be a list or None")
        if not isinstance(self.embedding_model, str):
            raise TypeError("embedding_model must be a string")
        if not isinstance(self.embedding_normalize, bool):
            raise TypeError("embedding_normalize must be a boolean")
        if not isinstance(self.embedding_batch_size, int):
            raise TypeError("embedding_batch_size must be an integer")
        if not isinstance(self.embedding_workers, int):
            raise TypeError("embedding_workers must be an integer")
        if not isinstance(self.file_queue_size, int):
            raise TypeError("file_queue_size must be an integer")
        if not isinstance(self.embedding_queue_size, int):
            raise TypeError("embedding_queue_size must be an integer")
        if not isinstance(self.vector_write_batch_size, int):
            raise TypeError("vector_write_batch_size must be an integer")
        if not isinstance(self.chunk_size, int):
            raise TypeError("chunk_size must be an integer")
        if not isinstance(self.chunk_overlap, int):
            raise TypeError("chunk_overlap must be an integer")
        if not isinstance(self.indexing_workers, int):
            raise TypeError("indexing_workers must be an integer")
        if not isinstance(self.max_file_size_bytes, int):
            raise TypeError("max_file_size_bytes must be an integer")
        if not isinstance(self.skip_binary_files, bool):
            raise TypeError("skip_binary_files must be a boolean")
        if not isinstance(self.skip_generated_files, bool):
            raise TypeError("skip_generated_files must be a boolean")
        if not isinstance(self.mcp_server_host, str):
            raise TypeError("mcp_server_host must be a string")
        if not isinstance(self.mcp_server_port, int):
            raise TypeError("mcp_server_port must be an integer")
        if not isinstance(self.watch_enabled, bool):
            raise TypeError("watch_enabled must be a boolean")
        if not isinstance(self.watch_debounce_ms, int):
            raise TypeError("watch_debounce_ms must be an integer")

        default_data_dir = self.data_dir is None
        default_db_path = self.db_path is None
        default_vector_path = self.vector_store_path is None

        if self.data_dir is None:
            self.data_dir = self._default_data_dir()
        else:
            self.data_dir = Path(self.data_dir)

        if self.db_path is None:
            self.db_path = self.data_dir / "metadata.db"
        else:
            self.db_path = Path(self.db_path)

        if self.vector_store_path is None:
            self.vector_store_path = self.data_dir / "vectors"
        else:
            self.vector_store_path = Path(self.vector_store_path)

        if self.included_patterns is None:
            self.included_patterns = [
                "*.py",
                "*.js",
                "*.ts",
                "*.jsx",
                "*.tsx",
                "*.go",
                "*.rs",
                "*.java",
                "*.c",
                "*.cpp",
                "*.h",
                "*.hpp",
                "*.cs",
                "*.rb",
                "*.php",
                "*.swift",
                "*.kt",
                "*.scala",
                "*.vue",
                "*.svelte",
                "*.yaml",
                "*.yml",
                "*.json",
                "*.toml",
                "*.md",
                "*.sql",
            ]
        if self.excluded_patterns is None:
            self.excluded_patterns = [
                ".*",
                "node_modules",
                "__pycache__",
                ".next",
                ".nuxt",
                ".svelte-kit",
                ".turbo",
                ".wrangler",
                ".cache",
                "coverage",
                "target",
                "build",
                "dist",
                "venv",
                ".venv",
                "env",
                ".env",
                "vendor",
                ".git",
                ".hg",
                ".svn",
                "package-lock.json",
                "bun.lock",
                "yarn.lock",
                "pnpm-lock.yaml",
                "poetry.lock",
                "Cargo.lock",
            ]

        if default_data_dir and (default_db_path or default_vector_path):
            try:
                self.data_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                # Restricted environments may block writes under the home directory.
                # Fall back to a global temp path so MCP can still persist shared state.
                self.data_dir = Path("/tmp") / "code-indexer"
                if default_db_path:
                    self.db_path = self.data_dir / "metadata.db"
                if default_vector_path:
                    self.vector_store_path = self.data_dir / "vectors"
                self.data_dir.mkdir(parents=True, exist_ok=True)

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.vector_store_path.mkdir(parents=True, exist_ok=True)


config = Config()


def get_config() -> Config:
    """Get the global configuration."""
    return config
```
