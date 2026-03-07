"""Main indexer orchestrating AST and semantic pipelines."""

import hashlib
from pathlib import Path
from datetime import datetime
from typing import Optional
from threading import Thread, Event, Lock
from queue import Queue, Empty
from dataclasses import dataclass

from config import Config
from storage.database import MetadataStore
from storage.vectorstore import VectorStore, EmbeddingGenerator
from indexer.ast_extractor import ASTExtractor, detect_language
from indexer.chunking import ChunkGenerator


@dataclass
class _EmbeddingTask:
    """Represents a chunk waiting for semantic indexing."""

    chunk_text: str
    file_path: str
    repo_id: str
    symbol_name: str | None
    start_line: int
    end_line: int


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

        stats = {"files_indexed": 0, "symbols_extracted": 0, "chunks_created": 0}
        files_to_index = list(self._get_files_to_index(repo_path))
        workers = max(1, self.config.indexing_workers)
        embedding_tasks: list[_EmbeddingTask] = []
        embedding_lock = Lock()

        if workers == 1 or len(files_to_index) <= 1:
            for file_path in files_to_index:
                try:
                    file_stats, file_embedding_tasks = self._index_file(repo_id, file_path)
                    stats["files_indexed"] += 1
                    stats["symbols_extracted"] += file_stats["symbols"]
                    stats["chunks_created"] += file_stats["chunks"]
                    embedding_tasks.extend(file_embedding_tasks)
                except Exception as e:
                    print(f"Error indexing {file_path}: {e}")
        else:
            file_queue: Queue[Path] = Queue()
            for file_path in files_to_index:
                file_queue.put(file_path)

            stats_lock = Lock()

            def _worker():
                while True:
                    try:
                        file_path = file_queue.get_nowait()
                    except Empty:
                        return

                    try:
                        file_stats, file_embedding_tasks = self._index_file(repo_id, file_path)
                        with stats_lock:
                            stats["files_indexed"] += 1
                            stats["symbols_extracted"] += file_stats["symbols"]
                            stats["chunks_created"] += file_stats["chunks"]
                        with embedding_lock:
                            embedding_tasks.extend(file_embedding_tasks)
                    except Exception as e:
                        print(f"Error indexing {file_path}: {e}")
                    finally:
                        file_queue.task_done()

            worker_count = min(workers, len(files_to_index))
            threads = [Thread(target=_worker, daemon=True) for _ in range(worker_count)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

        self._process_embedding_tasks(embedding_tasks)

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
        file_stats, embedding_tasks = self._index_file(repo_id, file_path)
        self._process_embedding_tasks(embedding_tasks)
        return file_stats

    def _index_file(self, repo_id: str, file_path: Path) -> tuple[dict, list[_EmbeddingTask]]:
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
            self.db.upsert_chunk(
                file_id=file_id,
                symbol_id=symbol_id_map.get(chunk.symbol_name),
                chunk_text=chunk.text,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
            )

            if len(chunk.text) > 10:
                embedding_tasks.append(
                    _EmbeddingTask(
                        chunk_text=chunk.text,
                        file_path=str(file_path),
                        repo_id=repo_id,
                        symbol_name=chunk.symbol_name,
                        start_line=chunk.start_line,
                        end_line=chunk.end_line,
                    )
                )

        return {"symbols": len(symbols), "chunks": len(chunks)}, embedding_tasks

    def _process_embedding_tasks(self, tasks: list[_EmbeddingTask]) -> None:
        """Run semantic indexing in a separate batched worker stage."""
        if not tasks:
            return

        batch_size = max(1, self.config.embedding_batch_size)
        worker_count = max(1, self.config.embedding_workers)

        if worker_count == 1:
            for batch in self._chunk_embedding_batches(tasks, batch_size):
                self._embed_batch(batch)
            return

        task_queue: Queue[list[_EmbeddingTask]] = Queue()
        for batch in self._chunk_embedding_batches(tasks, batch_size):
            task_queue.put(batch)

        def _embedding_worker():
            while True:
                try:
                    batch = task_queue.get_nowait()
                except Empty:
                    return
                try:
                    self._embed_batch(batch)
                finally:
                    task_queue.task_done()

        threads = [
            Thread(target=_embedding_worker, daemon=True)
            for _ in range(min(worker_count, task_queue.qsize()))
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    def _embed_batch(self, batch: list[_EmbeddingTask]) -> None:
        """Embed and persist one semantic batch."""
        vectors = self.embedding_generator.embed([task.chunk_text for task in batch])
        items = []
        for task, vector in zip(batch, vectors, strict=False):
            items.append(
                {
                    "chunk_text": task.chunk_text,
                    "file_path": task.file_path,
                    "repo_id": task.repo_id,
                    "symbol_name": task.symbol_name,
                    "start_line": task.start_line,
                    "end_line": task.end_line,
                    "vector": vector,
                }
            )
        self.vector_store.add_chunks(items)

    @staticmethod
    def _chunk_embedding_batches(
        tasks: list[_EmbeddingTask], batch_size: int
    ) -> list[list[_EmbeddingTask]]:
        """Split semantic tasks into fixed-size batches."""
        return [tasks[i : i + batch_size] for i in range(0, len(tasks), batch_size)]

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
        query_vector = self.embedding_generator.embed_single(query)
        return self.vector_store.search(query_vector, repo_id, top_k)

    def find_symbol(self, name: str, repo_id: str = None) -> list[dict]:
        """Find symbols by name."""
        return self.db.find_symbol(name, repo_id)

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
        self._stop_watcher(repo_id)
        self.db.delete_repo(repo_id)
        self.vector_store.delete_by_repo(repo_id)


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
