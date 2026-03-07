"""Search functionality for the indexer."""

import re
import shutil
import subprocess
from pathlib import Path


class SearchEngine:
    """Handles all search operations for indexed code."""

    def __init__(self, db, vector_store, embedding_generator, config):
        self.db = db
        self.vector_store = vector_store
        self.embedding_generator = embedding_generator
        self.config = config

    def search_semantic(
        self, query: str, repo_id: str = None, top_k: int = 10
    ) -> list[dict]:
        """Search using semantic embeddings."""
        resolved_repo_id = self.resolve_repo_id(repo_id)
        if repo_id and resolved_repo_id is None:
            return []
        query_vector = self.embedding_generator.embed_single(query)
        return self.vector_store.search(query_vector, resolved_repo_id, top_k)

    def search_code(
        self, query: str, repo_id: str = None, top_k: int = 10
    ) -> list[dict]:
        """Search code with semantic-first retrieval and text fallback."""
        semantic_results = self.search_semantic(query, repo_id, top_k)
        if semantic_results:
            return semantic_results

        resolved_repo_id = self.resolve_repo_id(repo_id)
        if repo_id and resolved_repo_id is None:
            return []

        cli_results = self._search_text_fallback(query, resolved_repo_id, top_k)
        if cli_results:
            return cli_results

        tokenized_terms = [t for t in re.split(r"\s+", query.strip()) if len(t) >= 2]
        search_terms = [query] + [
            t for t in tokenized_terms if t.lower() != query.lower()
        ]
        seen_chunk_ids: set[int] = set()
        keyword_results: list[dict] = []
        for term in search_terms:
            for row in self.db.search_chunks(term, resolved_repo_id, top_k * 2):
                chunk_id = int(row["id"])
                if chunk_id in seen_chunk_ids:
                    continue
                seen_chunk_ids.add(chunk_id)
                keyword_results.append(row)
                if len(keyword_results) >= top_k:
                    break
            if len(keyword_results) >= top_k:
                break

        return [
            {
                "id": str(row["id"]),
                "chunk_text": row["chunk_text"],
                "file_path": row["file_path"],
                "repo_id": row["repo_id"],
                "symbol_name": "",
                "start_line": row["start_line"],
                "end_line": row["end_line"],
                "distance": None,
                "match_type": "keyword",
            }
            for row in keyword_results
        ]

    def _search_text_fallback(
        self, query: str, repo_id: str | None, top_k: int
    ) -> list[dict]:
        """Fallback to filesystem text search with rg/ug/grep."""
        repo_paths: list[tuple[str, Path]] = []
        if repo_id:
            repo = self.db.get_repo(repo_id)
            if repo and repo.get("path"):
                repo_paths.append((repo_id, Path(repo["path"])))
        else:
            for repo in self.db.list_repos():
                path = repo.get("path")
                resolved_id = repo.get("repo_id")
                if path and resolved_id:
                    repo_paths.append((resolved_id, Path(path)))

        tokenized_terms = [t for t in re.split(r"\s+", query.strip()) if len(t) >= 2]
        search_terms = [query] + [
            t for t in tokenized_terms if t.lower() != query.lower()
        ]

        results: list[dict] = []
        seen: set[tuple[str, int, str]] = set()
        for current_repo_id, repo_path in repo_paths:
            if not repo_path.exists():
                continue
            for term in search_terms:
                for row in self._run_cli_text_search(
                    term, repo_path, current_repo_id, top_k
                ):
                    key = (row["file_path"], row["start_line"], row["chunk_text"])
                    if key in seen:
                        continue
                    seen.add(key)
                    results.append(row)
                    if len(results) >= top_k:
                        return results
        return results

    def _run_cli_text_search(
        self, query: str, base_path: Path, repo_id: str, top_k: int
    ) -> list[dict]:
        """Run CLI text search tools in order: rg, ug, grep."""
        tools: list[list[str]] = []
        if shutil.which("rg"):
            cmd = [
                "rg",
                "--line-number",
                "--no-heading",
                "--color=never",
                "--no-ignore",
                "--fixed-strings",
            ]
            for pattern in self.config.excluded_patterns:
                clean = pattern.strip()
                if not clean:
                    continue
                cmd.extend(["--glob", f"!**/{clean}"])
                cmd.extend(["--glob", f"!**/{clean}/**"])
            cmd.extend(["--", query, "."])
            tools.append(cmd)

        if shutil.which("ug"):
            cmd = ["ug", "-r", "--line-number", "--no-heading", "--fixed-strings"]
            for pattern in self.config.excluded_patterns:
                clean = pattern.strip()
                if not clean:
                    continue
                cmd.extend(["--ignore", f"**/{clean}/**"])
                cmd.extend(["--ignore", f"**/{clean}"])
            cmd.extend(["--", query, "."])
            tools.append(cmd)

        if shutil.which("grep"):
            cmd = ["grep", "-r", "-n", "-F"]
            for pattern in self.config.excluded_patterns:
                clean = pattern.strip()
                if not clean:
                    continue
                cmd.append(f"--exclude-dir={clean}")
                cmd.append(f"--exclude={clean}")
            cmd.extend(["--", query, "."])
            tools.append(cmd)

        for cmd in tools:
            try:
                process = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                    cwd=base_path,
                )
            except Exception:
                continue

            if process.returncode > 1:
                continue
            if not process.stdout:
                continue

            parsed = self._parse_cli_search_output(
                process.stdout, base_path, repo_id, top_k
            )
            if parsed:
                return parsed

        return []

    @staticmethod
    def _parse_cli_search_output(
        output: str, base_path: Path, repo_id: str, top_k: int
    ) -> list[dict]:
        """Parse grep-like output lines as search results."""
        parsed: list[dict] = []
        for line in output.splitlines():
            if not line or line.startswith("--"):
                continue
            parts = line.split(":", 2)
            if len(parts) < 3:
                continue
            rel_path, line_number, text = parts
            try:
                line_no = int(line_number)
            except ValueError:
                continue
            normalized = rel_path[2:] if rel_path.startswith("./") else rel_path
            file_path = str((base_path / normalized).resolve())
            parsed.append(
                {
                    "id": f"text:{file_path}:{line_no}",
                    "chunk_text": text,
                    "file_path": file_path,
                    "repo_id": repo_id,
                    "symbol_name": "",
                    "start_line": line_no,
                    "end_line": line_no,
                    "distance": None,
                    "match_type": "grep",
                }
            )
            if len(parsed) >= top_k:
                break
        return parsed

    def resolve_repo_id(self, repo_identifier: str | None) -> str | None:
        """Resolve a repo identifier that can be a repo_id or a repo name."""
        if not repo_identifier:
            return None

        if self.db.get_repo(repo_identifier):
            return repo_identifier

        for repo in self.db.list_repos():
            if repo.get("name") == repo_identifier:
                return repo.get("repo_id")

        return None
