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

    def __repr__(self):
        """Custom representation to avoid logging sensitive fields."""
        return f"Config(project_root={self.project_root!r}, data_dir={self.data_dir!r}, mcp_server_host={self.mcp_server_host!r})"

    @staticmethod
    def _default_data_dir() -> Path:
        """Resolve global data directory used across projects."""
        explicit = os.…


def get_config() -> Config:
    """Get the global configuration."""
    return config