"""Main indexer orchestrating AST and semantic pipelines."""

import hashlib
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from threading import Thread, Event, Lock
from queue import Queue, Empty

from config import Config
from storage.database import MetadataStore
from storage.vectorstore import VectorStore, EmbeddingGenerator
from indexer.ast_extractor import ASTExtractor, detect_language
from indexer.chunking import ChunkGenerator


@dataclass
class _EmbeddingTask:
    """Represents a chunk waiting for semantic indexing."""

    chunk_id: int
    chunk_task_id: int
    chunk_hash: str
    chunk_text: str
    file_path: str
    repo_id: str
    symbol_name: str | None
    start_line: int
    end_line: int


@dataclass
class _VectorWriteTask:
    """Represents a batch-ready vector write."""

    chunk_id: int
    chunk_task_id: int
    chunk_hash: str
    chunk_text: str
    file_path: str
    repo_id: str
    symbol_name: str | None
    start_line: int
    end_line: int
    vector: list[float]


class CodeIndexer:
    """Main indexer that coordinates AST and semantic pipelines."""

    def __init__(self, config: Config):
        self.config = config
        self.db = MetadataStore(config.db_path)
        self.vector_store = VectorStore(config.vector_store_path)
        self.embedding_generator = EmbeddingGenerator(
            config.embedding_model, config.embedding_normalize
        )
        self.ast_extractor = ASTExtractor()
        self.chunk_generator = ChunkGenerator(config.chunk_size, config.chunk_overlap)
        self._watchers: dict[str, "_FileWatcher"] = {}
        self._stop_event = Event()

    def index_repo(self, repo_path: Path, repo_name: Optional[str] = None) -> dict:
        """Index an entire repository and start watching for changes."""
        repo_name = repo_name or repo_path.name
        repo_id = self._generate_repo_id(repo_path)

        self.db.upsert_repo(repo_id, str(repo_path), repo_name)
        job_id = self.db.create_index_job(repo_id, status="running_structural")

        stats = {"files_indexed": 0, "symbols_extracted": 0, "chunks_created": 0}
        files_to_index = list(self._get_files_to_index(repo_path))
        workers = max(1, self.config.indexing_workers)
        file_queue: Queue[tuple[int, Path]] = Queue(maxsize=max(1, self.config.file_queue_size))
        embedding_queue: Queue[_EmbeddingTask | None] = Queue(
            maxsize=max(1, self.config.embedding_queue_size)
        )
        vector_queue: Queue[_VectorWriteTask | None] = Queue(
            maxsize=max(1, self.config.embedding_queue_size)
        )
        stats_lock = Lock()

        file_task_count = 0
        for file_path in files_to_index:
            if self._should_skip_file(file_path):
                continue
            content_hash = self._hash_file(file_path)
            language = detect_language(file_path) or "unknown"
            file_task_id = self.db.create_file_task(
                job_id, repo_id, str(file_path), content_hash, language
            )
            file_queue.put((file_task_id, file_path))
            file_task_count += 1

        def _file_worker():
            while True:
                try:
                    file_task_id, file_path = file_queue.get_nowait()
                except Empty:
                    return

                try:
                    self.db.update_file_task_status(file_task_id, "processing")
                    file_stats, file_embedding_tasks = self._index_file(
                        repo_id, job_id, file_path
                    )
                    with stats_lock:
                        stats["files_indexed"] += 1
                        stats["symbols_extracted"] += file_stats["symbols"]
                        stats["chunks_created"] += file_stats["chunks"]
                    for task in file_embedding_tasks:
                        embedding_queue.put(task)
                    self.db.update_file_task_status(file_task_id, "done")
                except Exception as e:
                    self.db.update_file_task_status(file_task_id, "failed", str(e))
                    print(f"Error indexing {file_path}: {e}")
                finally:
                    file_queue.task_done()

        def _embedding_worker():
            batch: list[_EmbeddingTask] = []
            while True:
                task = embedding_queue.get()
                if task is None:
                    if batch:
                        self._embed_batch(batch, vector_queue)
                    embedding_queue.task_done()
                    return

                batch.append(task)
                if len(batch) >= max(1, self.config.embedding_batch_size):
                    self._embed_batch(batch, vector_queue)
                    batch = []
                embedding_queue.task_done()

        def _vector_writer():
            batch: list[_VectorWriteTask] = []
            batch_size = max(1, self.config.vector_write_batch_size)
            while True:
                task = vector_queue.get()
                if task is None:
                    if batch:
                        self._flush_vector_batch(batch)
                    vector_queue.task_done()
                    return

                batch.append(task)
                if len(batch) >= batch_size:
                    self._flush_vector_batch(batch)
                    batch = []
                vector_queue.task_done()

        vector_thread = Thread(target=_vector_writer, daemon=True)
        vector_thread.start()

        embedding_threads = [
            Thread(target=_embedding_worker, daemon=True)
            for _ in range(max(1, self.config.embedding_workers))
        ]
        for thread in embedding_threads:
            thread.start()

        self.db.update_index_job_status(job_id, "running_structural")
        file_threads = [
            Thread(target=_file_worker, daemon=True)
            for _ in range(min(max(1, workers), max(1, file_task_count)))
        ]
        for thread in file_threads:
            thread.start()
        for thread in file_threads:
            thread.join()

        self.db.update_index_job_status(job_id, "running_semantic")
        for _ in embedding_threads:
            embedding_queue.put(None)
        embedding_queue.join()
        for thread in embedding_threads:
            thread.join()

        vector_queue.put(None)
        vector_queue.join()
        vector_thread.join()
        self.db.complete_index_job(job_id)

        if self.config.watch_enabled and repo_path.exists():
            self._start_watcher(repo_id, repo_path)

        return stats

    def _start_watcher(self, repo_id: str, repo_path: Path) -> None:
        """Start file watcher for a repository."""
        if repo_id in self._watchers:
            return

        watcher = _FileWatcher(repo_path, self, self.config.watch_debounce_ms)
        watcher.start()
        self._watchers[repo_id] = watcher

    def _stop_watcher(self, repo_id: str) -> None:
        """Stop file watcher for a repository."""
        if repo_id in self._watchers:
            self._watchers[repo_id].stop()
            del self._watchers[repo_id]

    def shutdown(self) -> None:
        """Stop all watchers."""
        self._stop_event.set()
        for watcher in self._watchers.values():
            watcher.stop()
        self._watchers.clear()

    def index_file(self, repo_path: Path, file_path: Path) -> dict:
        """Index a single file."""
        repo_id = self._generate_repo_id(repo_path)
        job_id = self.db.create_index_job(repo_id, status="running_structural")
        file_stats, embedding_tasks = self._index_file(repo_id, job_id, file_path)
        vector_queue: Queue[_VectorWriteTask | None] = Queue()
        for batch in self._chunk_embedding_batches(
            embedding_tasks, max(1, self.config.embedding_batch_size)
        ):
            self._embed_batch(batch, vector_queue)
        vector_batch: list[_VectorWriteTask] = []
        while not vector_queue.empty():
            vector_batch.append(vector_queue.get())
        if vector_batch:
            self._flush_vector_batch(vector_batch)
        self.db.complete_index_job(job_id)
        return file_stats

    def _index_file(
        self, repo_id: str, job_id: int, file_path: Path
    ) -> tuple[dict, list[_EmbeddingTask]]:
        """Index a single file (internal)."""
        content = file_path.read_text(encoding="utf-8", errors="ignore")
        content_hash = hashlib.sha256(content.encode()).hexdigest()

        existing_file = self.db.get_file(repo_id, str(file_path))
        if existing_file and existing_file["content_hash"] == content_hash:
            return {"symbols": 0, "chunks": 0}, []

        self.db.delete_file(repo_id, str(file_path))

        language = detect_language(file_path) or "unknown"
        file_id = self.db.upsert_file(
            repo_id=repo_id,
            file_path=str(file_path),
            content_hash=content_hash,
            language=language,
            size=len(content),
        )

        symbols, refs = self.ast_extractor.extract(file_path, content)

        symbol_id_map = {}
        for symbol in symbols:
            sym_id = self.db.upsert_symbol(
                file_id=file_id,
                name=symbol.name,
                symbol_type=symbol.symbol_type,
                start_line=symbol.start_line,
                end_line=symbol.end_line,
                signature=symbol.signature,
                full_content=symbol.full_content,
            )
            symbol_id_map[symbol.name] = sym_id

        for ref in refs:
            if ref.to_name in symbol_id_map:
                from_id = symbol_id_map.get(ref.from_name, 0)
                if from_id:
                    self.db.upsert_reference(
                        from_id, symbol_id_map[ref.to_name], ref.reference_type
                    )

        chunks = self.chunk_generator.chunk_file(content, symbols)
        embedding_tasks: list[_EmbeddingTask] = []

        for chunk in chunks:
            chunk_hash = self._chunk_hash(
                repo_id, str(file_path), chunk.text, chunk.start_line, chunk.end_line
            )
            chunk_id = self.db.upsert_chunk(
                file_id=file_id,
                symbol_id=symbol_id_map.get(chunk.symbol_name),
                chunk_hash=chunk_hash,
                chunk_text=chunk.text,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
            )

            if len(chunk.text) > 10:
                chunk_task_id = self.db.create_chunk_task(
                    job_id=job_id,
                    file_id=file_id,
                    chunk_hash=chunk_hash,
                    chunk_text=chunk.text,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    symbol_id=symbol_id_map.get(chunk.symbol_name),
                    embedding_model=self.config.embedding_model,
                    status="queued",
                )
                embedding_tasks.append(
                    _EmbeddingTask(
                        chunk_id=chunk_id,
                        chunk_task_id=chunk_task_id,
                        chunk_hash=chunk_hash,
                        chunk_text=chunk.text,
                        file_path=str(file_path),
                        repo_id=repo_id,
                        symbol_name=chunk.symbol_name,
                        start_line=chunk.start_line,
                        end_line=chunk.end_line,
                    )
                )

        return {"symbols": len(symbols), "chunks": len(chunks)}, embedding_tasks

    def _embed_batch(
        self, batch: list[_EmbeddingTask], vector_queue: Queue[_VectorWriteTask | None]
    ) -> None:
        """Embed and persist one semantic batch."""
        uncached_tasks: list[_EmbeddingTask] = []
        uncached_texts: list[str] = []

        for task in batch:
            cached = self.db.get_embedding_cache(
                task.chunk_hash, self.config.embedding_model
            )
            if cached is not None:
                self.db.update_chunk_task_status(task.chunk_task_id, "vector_pending")
                vector_queue.put(
                    _VectorWriteTask(
                        chunk_id=task.chunk_id,
                        chunk_task_id=task.chunk_task_id,
                        chunk_hash=task.chunk_hash,
                        chunk_text=task.chunk_text,
                        file_path=task.file_path,
                        repo_id=task.repo_id,
                        symbol_name=task.symbol_name,
                        start_line=task.start_line,
                        end_line=task.end_line,
                        vector=cached["vector"],
                    )
                )
                continue

            self.db.update_chunk_task_status(task.chunk_task_id, "embedding")
            uncached_tasks.append(task)
            uncached_texts.append(task.chunk_text)

        if not uncached_tasks:
            return

        vectors = self.embedding_generator.embed(uncached_texts)
        for task, vector in zip(uncached_tasks, vectors, strict=False):
            self.db.put_embedding_cache(
                task.chunk_hash, self.config.embedding_model, vector
            )
            self.db.update_chunk_task_status(task.chunk_task_id, "vector_pending")
            vector_queue.put(
                _VectorWriteTask(
                    chunk_id=task.chunk_id,
                    chunk_task_id=task.chunk_task_id,
                    chunk_hash=task.chunk_hash,
                    chunk_text=task.chunk_text,
                    file_path=task.file_path,
                    repo_id=task.repo_id,
                    symbol_name=task.symbol_name,
                    start_line=task.start_line,
                    end_line=task.end_line,
                    vector=vector,
                )
            )

    def _flush_vector_batch(self, batch: list[_VectorWriteTask]) -> None:
        """Persist a batch of vectors and update chunk task state."""
        if not batch:
            return

        ids = self.vector_store.add_chunks(
            [
                {
                    "chunk_text": task.chunk_text,
                    "file_path": task.file_path,
                    "repo_id": task.repo_id,
                    "symbol_name": task.symbol_name,
                    "start_line": task.start_line,
                    "end_line": task.end_line,
                    "vector": task.vector,
                }
                for task in batch
            ]
        )
        for task, embedding_id in zip(batch, ids, strict=False):
            self.db.update_chunk_embedding_id(task.chunk_id, embedding_id)
            self.db.update_chunk_task_status(
                task.chunk_task_id, "done", embedding_id=embedding_id
            )

    @staticmethod
    def _chunk_embedding_batches(
        tasks: list[_EmbeddingTask], batch_size: int
    ) -> list[list[_EmbeddingTask]]:
        """Split semantic tasks into fixed-size batches."""
        return [tasks[i : i + batch_size] for i in range(0, len(tasks), batch_size)]

    def _hash_file(self, file_path: Path) -> str:
        """Compute a content hash for a file."""
        content = file_path.read_text(encoding="utf-8", errors="ignore")
        return hashlib.sha256(content.encode()).hexdigest()

    def _chunk_hash(
        self, repo_id: str, file_path: str, chunk_text: str, start_line: int, end_line: int
    ) -> str:
        """Compute a stable hash for a semantic chunk."""
        payload = f"{repo_id}:{file_path}:{start_line}:{end_line}:{chunk_text}"
        return hashlib.sha256(payload.encode()).hexdigest()

    def _should_skip_file(self, file_path: Path) -> bool:
        """Skip binary, oversized, or generated files before indexing."""
        if self.config.max_file_size_bytes and file_path.stat().st_size > self.config.max_file_size_bytes:
            return True
        if self.config.skip_generated_files and self._looks_generated(file_path):
            return True
        if self.config.skip_binary_files and self._is_binary_file(file_path):
            return True
        return False

    def _is_binary_file(self, file_path: Path) -> bool:
        """Check whether a file looks binary."""
        try:
            with file_path.open("rb") as handle:
                return b"\0" in handle.read(1024)
        except OSError:
            return True

    def _looks_generated(self, file_path: Path) -> bool:
        """Best-effort generated file detection."""
        name = file_path.name.lower()
        if name.endswith(".min.js") or name.endswith(".min.css"):
            return True
        if "generated" in name or "autogen" in name:
            return True
        try:
            header = file_path.read_text(encoding="utf-8", errors="ignore")[:512].lower()
        except OSError:
            return True
        return "@generated" in header or "do not edit" in header

    def _get_files_to_index(self, repo_path: Path):
        """Get all files to index from a repository."""
        seen: set[Path] = set()
        for file_path in repo_path.rglob("*"):
            if not file_path.is_file():
                continue
            if self._should_exclude(file_path):
                continue
            if not self._should_include(file_path):
                continue
            if file_path in seen:
                continue
            seen.add(file_path)
            yield file_path

    def _should_include(self, file_path: Path) -> bool:
        """Check if a file matches configured include patterns."""
        if not self.config.included_patterns:
            return True

        return any(file_path.match(pattern) for pattern in self.config.included_patterns)

    def _should_exclude(self, file_path: Path) -> bool:
        """Check if a file should be excluded."""
        parts = file_path.parts

        for excluded in self.config.excluded_patterns:
            if excluded.startswith("."):
                for part in parts:
                    if part.startswith(excluded):
                        return True
            elif excluded in parts:
                return True

        return False

    def _generate_repo_id(self, repo_path: Path) -> str:
        """Generate a unique ID for a repository."""
        return hashlib.sha256(str(repo_path.resolve()).encode()).hexdigest()[:16]

    def search_semantic(
        self, query: str, repo_id: str = None, top_k: int = 10
    ) -> list[dict]:
        """Search using semantic embeddings."""
        resolved_repo_id = self.resolve_repo_id(repo_id)
        if repo_id and resolved_repo_id is None:
            return []
        query_vector = self.embedding_generator.embed_single(query)
        return self.vector_store.search(query_vector, resolved_repo_id, top_k)

    def search_code(self, query: str, repo_id: str = None, top_k: int = 10) -> list[dict]:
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
        search_terms = [query] + [t for t in tokenized_terms if t.lower() != query.lower()]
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
        search_terms = [query] + [t for t in tokenized_terms if t.lower() != query.lower()]

        results: list[dict] = []
        seen: set[tuple[str, int, str]] = set()
        for current_repo_id, repo_path in repo_paths:
            if not repo_path.exists():
                continue
            for term in search_terms:
                for row in self._run_cli_text_search(term, repo_path, current_repo_id, top_k):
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

    def find_symbol(self, name: str, repo_id: str = None) -> list[dict]:
        """Find symbols by name."""
        resolved_repo_id = self.resolve_repo_id(repo_id)
        if repo_id and resolved_repo_id is None:
            return []
        return self.db.find_symbol(name, resolved_repo_id)

    def get_references(self, symbol_id: int) -> dict:
        """Get references to and from a symbol."""
        return {
            "to": self.db.get_references_to(symbol_id),
            "from": self.db.get_references_from(symbol_id),
        }

    def get_call_graph(self, symbol_id: int, depth: int = 3) -> dict:
        """Get call graph for a symbol."""
        return self.db.get_call_graph(symbol_id, depth)

    def list_repos(self) -> list[dict]:
        """List all indexed repositories."""
        return self.db.list_repos()

    def delete_repo(self, repo_id: str) -> None:
        """Delete a repository and all its data."""
        resolved_repo_id = self.resolve_repo_id(repo_id) or repo_id
        self._stop_watcher(resolved_repo_id)
        self.db.delete_repo(resolved_repo_id)
        self.vector_store.delete_by_repo(resolved_repo_id)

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


class _FileWatcher:
    """Internal file watcher using Git for change detection."""

    def __init__(self, repo_path: Path, indexer: CodeIndexer, debounce_ms: int = 500):
        self.repo_path = repo_path
        self.indexer = indexer
        self.debounce_ms = debounce_ms / 1000.0
        self._stop_event = Event()
        self._last_hash = self._get_git_hash()
        self._thread: Thread | None = None

    def start(self):
        """Start watching for file changes."""
        self._stop_event.clear()
        self._thread = Thread(target=self._watch_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop watching for changes."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _watch_loop(self):
        """Main watching loop."""
        import time
        import subprocess

        while not self._stop_event.is_set():
            time.sleep(self.debounce_ms)

            current_hash = self._get_git_hash()
            if current_hash == self._last_hash:
                continue

            try:
                result = subprocess.run(
                    ["git", "status", "--porcelain"],
                    cwd=self.repo_path,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )

                for line in result.stdout.strip().split("\n"):
                    if not line:
                        continue

                    status = line[:2]
                    file_path = line[3:].strip()

                    if "D" in status:
                        self._handle_deletion(file_path)
                    elif status.strip():
                        self._handle_modification(file_path)

            except Exception as e:
                print(f"Error watching {self.repo_path}: {e}")

            self._last_hash = current_hash

    def _get_git_hash(self) -> str:
        """Get current Git HEAD hash."""
        import subprocess

        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                timeout=5,
            )
            return result.stdout.strip()
        except Exception:
            return ""

    def _handle_deletion(self, file_path: str):
        """Handle file deletion."""
        try:
            repo_id = self.indexer._generate_repo_id(self.repo_path)
            self.indexer.db.delete_file(repo_id, file_path)
            self.indexer.vector_store.delete_by_file(file_path, repo_id)
        except Exception as e:
            print(f"Error handling deletion: {e}")

    def _handle_modification(self, file_path: str):
        """Handle file modification."""
        try:
            self.indexer.index_file(self.repo_path, self.repo_path / file_path)
        except Exception as e:
            print(f"Error handling modification: {e}")
