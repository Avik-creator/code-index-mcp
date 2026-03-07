"""Symbol operations in metadata store."""

import sqlite3
from typing import Optional


class SymbolOperations:
    """Handle symbol-level operations."""

    def __init__(self, get_connection_fn):
        self._get_connection = get_connection_fn

    def upsert(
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
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO symbols (file_id, name, symbol_type, start_line, end_line, signature, full_content)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    file_id,
                    name,
                    symbol_type,
                    start_line,
                    end_line,
                    signature,
                    full_content,
                ),
            )
            return cursor.lastrowid

    def get_by_file(self, file_id: int) -> list[dict]:
        """Get all symbols for a file."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM symbols WHERE file_id = ?", (file_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    def find(self, name: str, repo_id: str = None) -> list[dict]:
        """Find symbols by name."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            if repo_id:
                rows = conn.execute(
                    """
                    SELECT s.*, f.file_path, f.repo_id
                    FROM symbols s
                    JOIN files f ON s.file_id = f.id
                    WHERE s.name = ? AND f.repo_id = ?
                """,
                    (name, repo_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT s.*, f.file_path, f.repo_id
                    FROM symbols s
                    JOIN files f ON s.file_id = f.id
                    WHERE s.name = ?
                """,
                    (name,),
                ).fetchall()
            return [dict(r) for r in rows]

    def upsert_reference(
        self, from_symbol_id: int, to_symbol_id: int, reference_type: str
    ) -> None:
        """Insert a symbol reference."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO symbol_references (from_symbol_id, to_symbol_id, reference_type)
                VALUES (?, ?, ?)
            """,
                (from_symbol_id, to_symbol_id, reference_type),
            )

    def get_references_to(self, symbol_id: int) -> list[dict]:
        """Get all references to a symbol."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT s.*, f.file_path, f.repo_id, sr.reference_type
                FROM symbol_references sr
                JOIN symbols s ON sr.from_symbol_id = s.id
                JOIN files f ON s.file_id = f.id
                WHERE sr.to_symbol_id = ?
            """,
                (symbol_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_references_from(self, symbol_id: int) -> list[dict]:
        """Get all references from a symbol."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT s.*, f.file_path, f.repo_id, sr.reference_type
                FROM symbol_references sr
                JOIN symbols s ON sr.to_symbol_id = s.id
                JOIN files f ON s.file_id = f.id
                WHERE sr.from_symbol_id = ?
            """,
                (symbol_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_call_graph(self, symbol_id: int, depth: int = 3) -> dict:
        """Get call graph for a symbol up to a given depth."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row

            visited = set()
            current_level = {symbol_id}
            graph = {symbol_id: {"calls": [], "called_by": []}}

            for _ in range(depth):
                if not current_level:
                    break

                next_level = set()
                for sid in current_level:
                    if sid in visited:
                        continue
                    visited.add(sid)

                    calls = conn.execute(
                        """
                        SELECT to_symbol_id FROM symbol_references
                        WHERE from_symbol_id = ? AND reference_type = 'call'
                    """,
                        (sid,),
                    ).fetchall()

                    called_by = conn.execute(
                        """
                        SELECT from_symbol_id FROM symbol_references
                        WHERE to_symbol_id = ? AND reference_type = 'call'
                    """,
                        (sid,),
                    ).fetchall()

                    graph[sid] = {
                        "calls": [r[0] for r in calls if r[0] not in visited],
                        "called_by": [r[0] for r in called_by if r[0] not in visited],
                    }

                    next_level.update(graph[sid]["calls"])
                    next_level.update(graph[sid]["called_by"])

                current_level = next_level

            return graph

    def upsert_chunk(
        self,
        file_id: int,
        symbol_id: Optional[int],
        chunk_hash: Optional[str],
        chunk_text: str,
        start_line: int,
        end_line: int,
        embedding_id: str = None,
    ) -> int:
        """Insert or update a chunk."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO chunks (file_id, symbol_id, chunk_hash, chunk_text, start_line, end_line, embedding_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    file_id,
                    symbol_id,
                    chunk_hash,
                    chunk_text,
                    start_line,
                    end_line,
                    embedding_id,
                ),
            )
            return cursor.lastrowid

    def get_chunks_by_file(self, file_id: int) -> list[dict]:
        """Get all chunks for a file."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM chunks WHERE file_id = ? ORDER BY start_line", (file_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    def search_chunks(
        self, query: str, repo_id: str | None = None, limit: int = 10
    ) -> list[dict]:
        """Keyword-search chunk text."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            like_term = f"%{query}%"
            if repo_id:
                rows = conn.execute(
                    """
                    SELECT c.id, c.chunk_text, c.start_line, c.end_line, f.file_path, f.repo_id
                    FROM chunks c
                    JOIN files f ON c.file_id = f.id
                    WHERE f.repo_id = ? AND c.chunk_text LIKE ?
                    ORDER BY LENGTH(c.chunk_text) ASC
                    LIMIT ?
                    """,
                    (repo_id, like_term, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT c.id, c.chunk_text, c.start_line, c.end_line, f.file_path, f.repo_id
                    FROM chunks c
                    JOIN files f ON c.file_id = f.id
                    WHERE c.chunk_text LIKE ?
                    ORDER BY LENGTH(c.chunk_text) ASC
                    LIMIT ?
                    """,
                    (like_term, limit),
                ).fetchall()
            return [dict(r) for r in rows]

    def update_chunk_embedding_id(self, chunk_id: int, embedding_id: str) -> None:
        """Update the stored embedding id for a chunk."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE chunks SET embedding_id = ? WHERE id = ?",
                (embedding_id, chunk_id),
            )
