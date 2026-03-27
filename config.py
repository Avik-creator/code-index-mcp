from dataclasses import dataclass
import os
from pathlib import Path

def validate_path(path: Path, name: str) -> None:
    if not path.exists():
        raise ValueError(f"{name} path does not exist: {path}")

def validate_positive(value: int, name: str) -> None:
    if value <= 0:
        raise ValueError(f"{name} must be positive, got {value}")

def validate_list(value: list, name: str) -> None:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list, got {type(value)}")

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
    included_patterns: list[str] = field(default_factory=list)
    excluded_patterns: list[str] = field(default_factory=list)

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
        # Validate paths
        if self.data_dir:
            validate_path(self.data_dir, "Data directory")
        if self.db_path:
            validate_path(self.db_path, "Database")
        if self.vector_store_path:
            validate_path(self.vector_store_path, "Vector store")

        # Validate numeric values
        validate_positive(self.embedding_batch_size, "Embedding batch size")
        validate_positive(self.embedding_workers, "Embedding workers")
        validate_positive(self.file_queue_size, "File queue size")
        validate_positive(self.embedding_queue_size, "Embedding queue size")
        validate_positive(self.vector_write_batch_size, "Vector write batch size")
        validate_positive(self.chunk_size, "Chunk size")
        validate_positive(self.chunk_overlap, "Chunk overlap")
        validate_positive(self.indexing_workers, "Indexing workers")
        validate_positive(self.max_file_size_bytes, "Max file size")
        validate_positive(self.watch_debounce_ms, "Watch debounce time")

        # Validate lists
        validate_list(self.included_patterns, "Included patterns")
        validate_list(self.excluded_patterns, "Excluded patterns")

    @staticmethod
    def _default_data_dir() -> Path:
        """Resolve global data directory used across projects."""
        explicit = os.…

def get_config() -> Config:
    """Get the global configuration."""
    return config