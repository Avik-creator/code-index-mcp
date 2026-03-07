"""Hash utilities for indexing."""

import hashlib
from pathlib import Path


def hash_file(file_path: Path) -> str:
    """Compute a content hash for a file."""
    content = file_path.read_text(encoding="utf-8", errors="ignore")
    return hashlib.sha256(content.encode()).hexdigest()


def chunk_hash(
    repo_id: str, file_path: str, chunk_text: str, start_line: int, end_line: int
) -> str:
    """Compute a stable hash for a semantic chunk."""
    payload = f"{repo_id}:{file_path}:{start_line}:{end_line}:{chunk_text}"
    return hashlib.sha256(payload.encode()).hexdigest()


def generate_repo_id(repo_path: Path) -> str:
    """Generate a deterministic repository ID from its resolved path."""
    return hashlib.sha256(str(repo_path.resolve()).encode()).hexdigest()[:16]
