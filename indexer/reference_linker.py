"""Rebuild symbol reference edges from extracted symbol content."""

from __future__ import annotations

import re

_IDENTIFIER_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")


def rebuild_repo_references(db, repo_id: str) -> int:
    """Rebuild call-style symbol references for an indexed repository."""
    with db.get_connection() as conn:
        conn.row_factory = __import__("sqlite3").Row
        rows = conn.execute(
            """
            SELECT s.id, s.name, s.full_content
            FROM symbols s
            JOIN files f ON s.file_id = f.id
            WHERE f.repo_id = ?
            """,
            (repo_id,),
        ).fetchall()

        symbols = [dict(row) for row in rows]
        if not symbols:
            return 0

        symbol_ids = [symbol["id"] for symbol in symbols]
        placeholders = ",".join("?" for _ in symbol_ids)
        conn.execute(
            f"""
            DELETE FROM symbol_references
            WHERE from_symbol_id IN ({placeholders}) OR to_symbol_id IN ({placeholders})
            """,
            [*symbol_ids, *symbol_ids],
        )

        name_to_ids: dict[str, list[int]] = {}
        for symbol in symbols:
            name = symbol.get("name")
            if not name:
                continue
            name_to_ids.setdefault(name, []).append(symbol["id"])

        edge_set: set[tuple[int, int, str]] = set()
        for symbol in symbols:
            from_id = symbol["id"]
            content = symbol.get("full_content") or ""
            tokens = set(_IDENTIFIER_RE.findall(content))
            for token in tokens:
                target_ids = name_to_ids.get(token)
                if not target_ids:
                    continue
                for to_id in target_ids:
                    if to_id != from_id:
                        edge_set.add((from_id, to_id, "call"))

        if edge_set:
            conn.executemany(
                """
                INSERT INTO symbol_references (from_symbol_id, to_symbol_id, reference_type)
                VALUES (?, ?, ?)
                """,
                sorted(edge_set),
            )

        return len(edge_set)
