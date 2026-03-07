"""Configuration for the code indexer."""

import os
from pathlib import Path
from dataclasses import dataclass


@dataclass
class Config:
    """Main configuration for the code indexer."""

    # Project paths
    project_root: Path = Path(__file__).parent
    data_dir: Path = project_root / ".code-indexer"

    # Database
    db_path: Path = data_dir / "metadata.db"

    # Vector store
    vector_store_path: Path = data_dir / "vectors"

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

    def __post_init__(self):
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
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.vector_store_path.mkdir(parents=True, exist_ok=True)


config = Config()


def get_config() -> Config:
    """Get the global configuration."""
    return config
