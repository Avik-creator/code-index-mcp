"""Embedding and vector batch processing."""

from queue import Queue
from dataclasses import dataclass


@dataclass
class VectorWriteTask:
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


class EmbeddingProcessor:
    """Handles embedding and vector batch processing."""

    def __init__(self, db, config, embedding_generator, vector_store):
        self.db = db
        self.config = config
        self.embedding_generator = embedding_generator
        self.vector_store = vector_store

    def embed_batch(self, batch, vector_queue: Queue) -> None:
        """Embed and persist one semantic batch."""
        uncached_tasks = []
        uncached_texts = []

        for task in batch:
            cached = self.db.get_embedding_cache(
                task.chunk_hash, self.config.embedding_model
            )
            if cached is not None:
                self.db.update_chunk_task_status(task.chunk_task_id, "vector_pending")
                vector_queue.put(
                    VectorWriteTask(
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
                VectorWriteTask(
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

    def flush_vector_batch(self, batch) -> None:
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
    def chunk_embedding_batches(tasks, batch_size: int):
        """Split semantic tasks into fixed-size batches."""
        return [tasks[i : i + batch_size] for i in range(0, len(tasks), batch_size)]
