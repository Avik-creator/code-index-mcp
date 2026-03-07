"""File operations in metadata store."""

import sqlite3
from typing import Optional


class FileOperations:
    """Handle file-level operations."""

    def __init__(self, get_connection_fn):
        self._get_connection = get_connection_fn

    def upsert(
        self, repo_id: str, file_path: str, content_hash: str, language: str, size: int
    ) -> int:
        """Insert or update a file, returns file ID."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO files (repo_id, file_path, content_hash, language, size)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(repo_id, file_path) DO UPDATE SET
                    content_hash = excluded.content_hash,
                    language = excluded.language,
                    size = excluded.size,
                    indexed_at = CURRENT_TIMESTAMP
            """,
                (repo_id, file_path, content_hash, language, size),
            )
            return cursor.lastrowid

    def get(self, repo_id: str, file_path: str) -> Optional[dict]:
        """Get a file by path."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM files WHERE repo_id = ? AND file_path = ?",
                (repo_id, file_path),
            ).fetchone()
            return dict(row) if row else None

    def delete(self, repo_id: str, file_path: str) -> None:
        """Delete a file and its associated data."""
        with self._get_connection() as conn:
            file_row = conn.execute(
                "SELECT id FROM files WHERE repo_id = ? AND file_path = ?",
                (repo_id, file_path),
            ).fetchone()
            if file_row:
                file_id = file_row[0]
                conn.execute(
                    "DELETE FROM symbol_references WHERE from_symbol_id IN (SELECT id FROM symbols WHERE file_id = ?)",
                    (file_id,),
                )
                conn.execute(
                    "DELETE FROM symbol_references WHERE to_symbol_id IN (SELECT id FROM symbols WHERE file_id = ?)",
                    (file_id,),
                )
                conn.execute("DELETE FROM symbols WHERE file_id = ?", (file_id,))
                conn.execute("DELETE FROM chunks WHERE file_id = ?", (file_id,))
                conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
