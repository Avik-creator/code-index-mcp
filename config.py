"""Configuration for the code indexer."""

import os
import platform
from pathlib import Path
from dataclasses import dataclass


@dataclass
class Config:
    """Main configuration for the code indexer."""

    # Project paths
    project_root: Path = Path(__file__).parent
    data_dir: Path | None = None

    # Database
    db_path: Path | None = None

    # Vector store
    vector_store_path: Path | None = None

    # Indexing
    included_patterns: list[str] = None
    excluded_patterns: list[str] = None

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

        system = platform.system()
        if system == "Windows":
            local_app_data = os.getenv("LOCALAPPDATA") or os.getenv("APPDATA")
            if local_app_data:
                return Path(local_app_data).expanduser() / "code-indexer"
            return Path.home() / "AppData" / "Local" / "code-indexer"

        if system == "Darwin":
            return Path.home() / "Library" / "Application Support" / "code-indexer"

        xdg_data_home = os.getenv("XDG_DATA_HOME")
        if xdg_data_home:
            return Path(xdg_data_home).expanduser() / "code-indexer"

        return Path.home() / ".local" / "share" / "code-indexer"

    def __post_init__(self):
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
