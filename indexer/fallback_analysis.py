"""Fallback analyzers for dependencies and symbol relationships."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


_IMPORT_RE = re.compile(
    r"^\s*(?:from\s+([\w\.]+)\s+import\s+|import\s+([\w\., ]+))", re.MULTILINE
)
_JS_IMPORT_RE = re.compile(
    r"^\s*import\s+(?:.+?\s+from\s+)?[\"']([^\"']+)[\"']", re.MULTILINE
)
_REQUIRE_RE = re.compile(r"require\([\"']([^\"']+)[\"']\)")
_GO_SINGLE_IMPORT_RE = re.compile(r"^\s*import\s+[\"`]([^\"`]+)[\"`]\s*$")
_GO_BLOCK_IMPORT_RE = re.compile(r"^\s*import\s*\((.*?)\)", re.MULTILINE | re.DOTALL)
_QUOTED_TOKEN_RE = re.compile(r"[\"`]([^\"`]+)[\"`]")


def _symbol_row(db, symbol_id: int) -> dict[str, Any] | None:
    with db.get_connection() as conn:
        conn.row_factory = __import__("sqlite3").Row
        row = conn.execute(
            """
            SELECT s.*, f.file_path, f.repo_id
            FROM symbols s
            JOIN files f ON s.file_id = f.id
            WHERE s.id = ?
            """,
            (symbol_id,),
        ).fetchone()
        return dict(row) if row else None


def _symbols_in_repo(db, repo_id: str) -> list[dict[str, Any]]:
    with db.get_connection() as conn:
        conn.row_factory = __import__("sqlite3").Row
        rows = conn.execute(
            """
            SELECT s.*, f.file_path, f.repo_id
            FROM symbols s
            JOIN files f ON s.file_id = f.id
            WHERE f.repo_id = ?
            """,
            (repo_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def _contains_identifier(haystack: str, needle: str) -> bool:
    if not haystack or not needle:
        return False
    return re.search(rf"\b{re.escape(needle)}\b", haystack) is not None


def infer_references(db, symbol_id: int) -> dict[str, list[dict[str, Any]]]:
    """Infer references using symbol bodies when explicit edges are unavailable."""
    target = _symbol_row(db, symbol_id)
    if not target:
        return {"to": [], "from": []}

    symbols = _symbols_in_repo(db, target["repo_id"])
    to_refs: list[dict[str, Any]] = []
    from_refs: list[dict[str, Any]] = []

    for symbol in symbols:
        sid = symbol.get("id")
        if sid == symbol_id:
            continue

        content = symbol.get("full_content") or ""
        if _contains_identifier(content, target["name"]):
            to_refs.append({**symbol, "reference_type": "inferred_call"})

        target_content = target.get("full_content") or ""
        if _contains_identifier(target_content, symbol.get("name", "")):
            from_refs.append({**symbol, "reference_type": "inferred_call"})

    return {"to": to_refs, "from": from_refs}


def infer_call_graph(
    db, symbol_id: int, depth: int = 3
) -> dict[int, dict[str, list[int]]]:
    """Infer a single-hop call graph from inferred references."""
    refs = infer_references(db, symbol_id)
    calls = [item["id"] for item in refs["from"] if item.get("id") is not None]
    called_by = [item["id"] for item in refs["to"] if item.get("id") is not None]
    _ = depth
    return {symbol_id: {"calls": calls, "called_by": called_by}}


def infer_dependencies(
    file_path: str, symbols: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Infer import dependencies from content when import symbols are missing."""
    explicit = [s for s in symbols if s.get("symbol_type") == "import"]
    if explicit:
        return explicit

    text = Path(file_path).read_text(encoding="utf-8", errors="ignore")
    deps: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_dep(name: str, line: int = 0) -> None:
        normalized = name.strip()
        if not normalized or normalized in seen:
            return
        seen.add(normalized)
        deps.append(
            {
                "id": None,
                "name": normalized,
                "symbol_type": "import",
                "start_line": line,
                "end_line": line,
                "signature": "",
                "full_content": "",
            }
        )

    for match in _IMPORT_RE.finditer(text):
        from_mod, import_list = match.groups()
        line_no = text.count("\n", 0, match.start()) + 1
        if from_mod:
            add_dep(from_mod, line_no)
        if import_list:
            for item in import_list.split(","):
                token = item.strip().split(" as ", 1)[0]
                if token:
                    add_dep(token, line_no)

    for regex in (_JS_IMPORT_RE, _REQUIRE_RE):
        for match in regex.finditer(text):
            line_no = text.count("\n", 0, match.start()) + 1
            add_dep(match.group(1), line_no)

    for match in _GO_SINGLE_IMPORT_RE.finditer(text):
        line_no = text.count("\n", 0, match.start()) + 1
        add_dep(match.group(1), line_no)

    for block_match in _GO_BLOCK_IMPORT_RE.finditer(text):
        line_no = text.count("\n", 0, block_match.start()) + 1
        block_body = block_match.group(1)
        for token_match in _QUOTED_TOKEN_RE.finditer(block_body):
            add_dep(token_match.group(1), line_no)

    return deps
