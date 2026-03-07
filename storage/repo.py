"""Repository operations in metadata store."""

import sqlite3
from pathlib import Path
from typing import Optional


class RepoOperations:
    """Handle repository-level operations."""

    def __init__(self, get_connection_fn):
        self._get_connection = get_connection_fn

    def upsert(self, repo_id: str, path: str, name: str) -> None:
        """Insert or update a repository."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO repos (repo_id, path, name, last_updated)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(repo_id) DO UPDATE SET
                    path = excluded.path,
                    name = excluded.name,
                    last_updated = CURRENT_TIMESTAMP
            """,
                (repo_id, path, name),
            )

    def get(self, repo_id: str) -> Optional[dict]:
        """Get a repository by ID."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM repos WHERE repo_id = ?", (repo_id,)
            ).fetchone()
            return dict(row) if row else None

    def list(self) -> list[dict]:
        """List all repositories."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM repos ORDER BY last_updated DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def delete(self, repo_id: str) -> None:
        """Delete a repository and all associated data."""
        with self._get_connection() as conn:
            file_ids = conn.execute(
                "SELECT id FROM files WHERE repo_id = ?", (repo_id,)
            ).fetchall()
            for (fid,) in file_ids:
                conn.execute(
                    "DELETE FROM symbol_references WHERE from_symbol_id IN (SELECT id FROM symbols WHERE file_id = ?)",
                    (fid,),
                )
                conn.execute(
                    "DELETE FROM symbol_references WHERE to_symbol_id IN (SELECT id FROM symbols WHERE file_id = ?)",
                    (fid,),
                )
                conn.execute("DELETE FROM symbols WHERE file_id = ?", (fid,))
                conn.execute("DELETE FROM chunks WHERE file_id = ?", (fid,))
            conn.execute("DELETE FROM files WHERE repo_id = ?", (repo_id,))
            conn.execute("DELETE FROM repos WHERE repo_id = ?", (repo_id,))
