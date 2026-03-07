"""Storage layer for metadata using SQLite."""

import sqlite3
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from storage.repo import RepoOperations
from storage.files import FileOperations
from storage.symbols import SymbolOperations


@dataclass
class FileRecord:
    """Represents an indexed file."""

    id: Optional[int]
    repo_id: str
    file_path: str
    content_hash: str
    language: str
    size: int
    indexed_at: datetime


class MetadataStore:
    """SQLite-based metadata storage."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_db()
        self._repo_ops = RepoOperations(self.get_connection)
        self._file_ops = FileOperations(self.get_connection)
        self._symbol_ops = SymbolOperations(self.get_connection)

    def _init_db(self):
        """Initialize database schema."""
        with self.get_connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS repos (
                    id INTEGER PRIMARY KEY,
                    repo_id TEXT UNIQUE NOT NULL,
                    path TEXT NOT NULL,
                    name TEXT NOT NULL,
                    indexed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY,
                    repo_id TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    language TEXT,
                    size INTEGER,
                    indexed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (repo_id) REFERENCES repos(repo_id),
                    UNIQUE(repo_id, file_path)
                );

                CREATE TABLE IF NOT EXISTS symbols (
                    id INTEGER PRIMARY KEY,
                    file_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    symbol_type TEXT NOT NULL,
                    start_line INTEGER NOT NULL,
                    end_line INTEGER NOT NULL,
                    signature TEXT,
                    full_content TEXT,
                    FOREIGN KEY (file_id) REFERENCES files(id)
                );

                CREATE TABLE IF NOT EXISTS symbol_references (
                    id INTEGER PRIMARY KEY,
                    from_symbol_id INTEGER NOT NULL,
                    to_symbol_id INTEGER NOT NULL,
                    reference_type TEXT NOT NULL,
                    FOREIGN KEY (from_symbol_id) REFERENCES symbols(id),
                    FOREIGN KEY (to_symbol_id) REFERENCES symbols(id)
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY,
                    file_id INTEGER NOT NULL,
                    symbol_id INTEGER,
                    chunk_text TEXT NOT NULL,
                    start_line INTEGER NOT NULL,
                    end_line INTEGER NOT NULL,
                    embedding_id TEXT,
                    FOREIGN KEY (file_id) REFERENCES files(id),
                    FOREIGN KEY (symbol_id) REFERENCES symbols(id)
                );

                CREATE INDEX IF NOT EXISTS idx_files_repo ON files(repo_id);
                CREATE INDEX IF NOT EXISTS idx_files_path ON files(file_path);
                CREATE INDEX IF NOT EXISTS idx_symbols_file ON symbols(file_id);
                CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(name);
                CREATE INDEX IF NOT EXISTS idx_symbols_type ON symbols(symbol_type);
                CREATE INDEX IF NOT EXISTS idx_references_from ON symbol_references(from_symbol_id);
                CREATE INDEX IF NOT EXISTS idx_references_to ON symbol_references(to_symbol_id);
                CREATE INDEX IF NOT EXISTS idx_chunks_file ON chunks(file_id);
            """)

    def get_connection(self):
        """Get a database connection."""
        return sqlite3.connect(self.db_path)

    def upsert_repo(self, repo_id: str, path: str, name: str) -> None:
        """Insert or update a repository."""
        self._repo_ops.upsert(repo_id, path, name)

    def get_repo(self, repo_id: str) -> Optional[dict]:
        """Get a repository by ID."""
        return self._repo_ops.get(repo_id)

    def list_repos(self) -> list[dict]:
        """List all repositories."""
        return self._repo_ops.list()

    def upsert_file(
        self, repo_id: str, file_path: str, content_hash: str, language: str, size: int
    ) -> int:
        """Insert or update a file, returns file ID."""
        return self._file_ops.upsert(repo_id, file_path, content_hash, language, size)

    def get_file(self, repo_id: str, file_path: str) -> Optional[dict]:
        """Get a file by path."""
        return self._file_ops.get(repo_id, file_path)

    def delete_file(self, repo_id: str, file_path: str) -> None:
        """Delete a file and its associated data."""
        self._file_ops.delete(repo_id, file_path)

    def upsert_symbol(
        self,
        file_id: int,
        name: str,
        symbol_type: str,
        start_line: int,
        end_line: int,
        signature: str,
        full_content: str,
    ) -> int:
        """Insert or update a symbol."""
        return self._symbol_ops.upsert(
            file_id, name, symbol_type, start_line, end_line, signature, full_content
        )

    def get_symbols_by_file(self, file_id: int) -> list[dict]:
        """Get all symbols for a file."""
        return self._symbol_ops.get_by_file(file_id)

    def find_symbol(self, name: str, repo_id: str = None) -> list[dict]:
        """Find symbols by name."""
        return self._symbol_ops.find(name, repo_id)

    def upsert_reference(
        self, from_symbol_id: int, to_symbol_id: int, reference_type: str
    ) -> None:
        """Insert a symbol reference."""
        self._symbol_ops.upsert_reference(from_symbol_id, to_symbol_id, reference_type)

    def get_references_to(self, symbol_id: int) -> list[dict]:
        """Get all references to a symbol."""
        return self._symbol_ops.get_references_to(symbol_id)

    def get_references_from(self, symbol_id: int) -> list[dict]:
        """Get all references from a symbol."""
        return self._symbol_ops.get_references_from(symbol_id)

    def get_call_graph(self, symbol_id: int, depth: int = 3) -> dict:
        """Get call graph for a symbol."""
        return self._symbol_ops.get_call_graph(symbol_id, depth)

    def upsert_chunk(
        self,
        file_id: int,
        symbol_id: Optional[int],
        chunk_text: str,
        start_line: int,
        end_line: int,
        embedding_id: str = None,
    ) -> int:
        """Insert or update a chunk."""
        return self._symbol_ops.upsert_chunk(
            file_id, symbol_id, chunk_text, start_line, end_line, embedding_id
        )

    def get_chunks_by_file(self, file_id: int) -> list[dict]:
        """Get all chunks for a file."""
        return self._symbol_ops.get_chunks_by_file(file_id)

    def delete_repo(self, repo_id: str) -> None:
        """Delete a repository and all associated data."""
        self._repo_ops.delete(repo_id)
