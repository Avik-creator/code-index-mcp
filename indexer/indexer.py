"""Main indexer orchestrating AST and semantic pipelines."""

import hashlib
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
from indexer.watcher import FileWatcher
from indexer.file_processor import FileProcessor
from indexer.fallback_analysis import infer_call_graph, infer_dependencies, infer_references
from indexer.reference_linker import rebuild_repo_references
from storage.search import SearchEngine
from storage.embedding_processor import EmbeddingProcessor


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
        self.search_engine = SearchEngine(
            self.db, self.vector_store, self.embedding_generator, config
        )
        self.file_processor = FileProcessor(config)
        self.embedding_processor = EmbeddingProcessor(
            self.db, config, self.embedding_generator, self.vector_store
        )
        self._watchers: dict[str, "FileWatcher"] = {}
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
        file_queue: Queue[tuple[int, Path]] = Queue(
            maxsize=max(1, self.config.file_queue_size)
        )
        embedding_queue: Queue[_EmbeddingTask | None] = Queue(
            maxsize=max(1, self.config.embedding_queue_size)
        )
        vector_queue: Queue = Queue(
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
        rebuild_repo_references(self.db, repo_id)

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

        watcher = FileWatcher(repo_path, self, self.config.watch_debounce_ms)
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
        self.db.upsert_repo(repo_id, str(repo_path), repo_path.name)

        if not file_path.exists() or not file_path.is_file():
            self.db.delete_file(repo_id, str(file_path))
            self.vector_store.delete_by_file(str(file_path), repo_id)
            return {"symbols": 0, "chunks": 0}

        if (
            self._should_exclude(file_path)
            or not self._should_include(file_path)
            or self._should_skip_file(file_path)
        ):
            self.db.delete_file(repo_id, str(file_path))
            self.vector_store.delete_by_file(str(file_path), repo_id)
            return {"symbols": 0, "chunks": 0}

        job_id = self.db.create_index_job(repo_id, status="running_structural")
        file_stats, embedding_tasks = self._index_file(repo_id, job_id, file_path)
        rebuild_repo_references(self.db, repo_id)
        vector_queue: Queue = Queue()
        for batch in self._chunk_embedding_batches(
            embedding_tasks, max(1, self.config.embedding_batch_size)
        ):
            self._embed_batch(batch, vector_queue)
        vector_batch: list = []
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

    def _embed_batch(self, batch: list[_EmbeddingTask], vector_queue: Queue) -> None:
        """Embed and persist one semantic batch."""
        self.embedding_processor.embed_batch(batch, vector_queue)

    def _flush_vector_batch(self, batch: list) -> None:
        """Persist a batch of vectors and update chunk task state."""
        self.embedding_processor.flush_vector_batch(batch)

    @staticmethod
    def _chunk_embedding_batches(
        tasks: list[_EmbeddingTask], batch_size: int
    ) -> list[list[_EmbeddingTask]]:
        """Split semantic tasks into fixed-size batches."""
        return EmbeddingProcessor.chunk_embedding_batches(tasks, batch_size)

    def _hash_file(self, file_path: Path) -> str:
        """Compute a content hash for a file."""
        content = file_path.read_text(encoding="utf-8", errors="ignore")
        return hashlib.sha256(content.encode()).hexdigest()

    def _chunk_hash(
        self,
        repo_id: str,
        file_path: str,
        chunk_text: str,
        start_line: int,
        end_line: int,
    ) -> str:
        """Compute a stable hash for a semantic chunk."""
        payload = f"{repo_id}:{file_path}:{start_line}:{end_line}:{chunk_text}"
        return hashlib.sha256(payload.encode()).hexdigest()

    def _should_skip_file(self, file_path: Path) -> bool:
        """Skip binary, oversized, or generated files before indexing."""
        return self.file_processor.should_skip_file(file_path)

    def _get_files_to_index(self, repo_path: Path):
        """Get all files to index from a repository."""
        return self.file_processor.get_files_to_index(repo_path)

    def _should_include(self, file_path: Path) -> bool:
        """Check if a file matches configured include patterns."""
        return self.file_processor.should_include(file_path)

    def _should_exclude(self, file_path: Path) -> bool:
        """Check if a file should be excluded."""
        return self.file_processor.should_exclude(file_path)

    def _generate_repo_id(self, repo_path: Path) -> str:
        """Generate a unique ID for a repository."""
        return hashlib.sha256(str(repo_path.resolve()).encode()).hexdigest()[:16]

    def search_semantic(
        self, query: str, repo_id: str = None, top_k: int = 10
    ) -> list[dict]:
        """Search using semantic embeddings."""
        return self.search_engine.search_semantic(query, repo_id, top_k)

    def search_code(
        self, query: str, repo_id: str = None, top_k: int = 10
    ) -> list[dict]:
        """Search code with semantic-first retrieval and text fallback."""
        return self.search_engine.search_code(query, repo_id, top_k)

    def find_symbol(self, name: str, repo_id: str = None) -> list[dict]:
        """Find symbols by name."""
        resolved_repo_id = self.search_engine.resolve_repo_id(repo_id)
        if repo_id and resolved_repo_id is None:
            return []
        return self.db.find_symbol(name, resolved_repo_id)

    def get_references(self, symbol_id: int) -> dict:
        """Get references to and from a symbol."""
        refs = {
            "to": self.db.get_references_to(symbol_id),
            "from": self.db.get_references_from(symbol_id),
        }
        if refs["to"] or refs["from"]:
            return refs
        return infer_references(self.db, symbol_id)

    def get_call_graph(self, symbol_id: int, depth: int = 3) -> dict:
        """Get call graph for a symbol."""
        graph = self.db.get_call_graph(symbol_id, depth)
        if any(node.get("calls") or node.get("called_by") for node in graph.values()):
            return graph
        return infer_call_graph(self.db, symbol_id, depth)

    def get_dependencies(
        self, file_path: str, repo_id: str | None = None
    ) -> list[dict] | None:
        """Get import dependencies for a file with parser-independent fallback."""
        file_info = self.db.get_file(repo_id, file_path)
        if not file_info:
            return None
        symbols = self.db.get_symbols_by_file(file_info["id"])
        return infer_dependencies(file_path, symbols)

    def list_repos(self) -> list[dict]:
        """List all indexed repositories."""
        return self.db.list_repos()

    def delete_repo(self, repo_id: str) -> None:
        """Delete a repository and all its data."""
        resolved_repo_id = self.search_engine.resolve_repo_id(repo_id) or repo_id
        self._stop_watcher(resolved_repo_id)
        self.db.delete_repo(resolved_repo_id)
        self.vector_store.delete_by_repo(resolved_repo_id)

    def resolve_repo_id(self, repo_identifier: str | None) -> str | None:
        """Resolve a repo identifier that can be a repo_id or a repo name."""
        return self.search_engine.resolve_repo_id(repo_identifier)
