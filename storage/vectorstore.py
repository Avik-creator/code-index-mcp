"""Vector store using ChromaDB."""

from pathlib import Path
from typing import Optional
import uuid
import io
import os
from threading import Lock
from contextlib import contextmanager, redirect_stderr, redirect_stdout


@contextmanager
def _silence_output():
    """Suppress Python and native stdout/stderr for noisy third-party calls."""
    devnull_fd = os.open(os.devnull, os.O_WRONLY)
    stdout_fd = os.dup(1)
    stderr_fd = os.dup(2)
    try:
        os.dup2(devnull_fd, 1)
        os.dup2(devnull_fd, 2)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            yield
    finally:
        os.dup2(stdout_fd, 1)
        os.dup2(stderr_fd, 2)
        os.close(stdout_fd)
        os.close(stderr_fd)
        os.close(devnull_fd)


class VectorStore:
    """ChromaDB-based vector store for embeddings."""

    def __init__(self, store_path: Path):
        self.store_path = store_path
        self._client = None
        self._collection = None
        self._init_store()

    def _init_store(self):
        """Initialize the vector store."""
        try:
            import chromadb

            self._client = chromadb.Client()
        except ImportError:
            self._client = None

    def _get_collection(self):
        """Get or create the collection."""
        if self._client is None:
            return None

        if self._collection is None:
            try:
                self._collection = self._client.get_or_create_collection(
                    name="code_chunks", metadata={"hnsw:space": "cosine"}
                )
            except Exception:
                self._collection = None

        return self._collection

    def add_chunk(
        self,
        chunk_text: str,
        file_path: str,
        repo_id: str,
        symbol_name: Optional[str],
        start_line: int,
        end_line: int,
        vector: list[float],
    ) -> str:
        """Add a chunk with embedding to the store."""
        collection = self._get_collection()
        if collection is None:
            return ""

        chunk_id = str(uuid.uuid4())

        collection.add(
            ids=[chunk_id],
            embeddings=[vector],
            metadatas=[
                {
                    "file_path": file_path,
                    "repo_id": repo_id,
                    "symbol_name": symbol_name or "",
                    "start_line": start_line,
                    "end_line": end_line,
                }
            ],
            documents=[chunk_text],
        )
        return chunk_id

    def add_chunks(self, items: list[dict]) -> list[str]:
        """Add multiple chunks with embeddings to the store in one call."""
        collection = self._get_collection()
        if collection is None or not items:
            return []

        chunk_ids = [str(uuid.uuid4()) for _ in items]
        collection.add(
            ids=chunk_ids,
            embeddings=[item["vector"] for item in items],
            metadatas=[
                {
                    "file_path": item["file_path"],
                    "repo_id": item["repo_id"],
                    "symbol_name": item["symbol_name"] or "",
                    "start_line": item["start_line"],
                    "end_line": item["end_line"],
                }
                for item in items
            ],
            documents=[item["chunk_text"] for item in items],
        )
        return chunk_ids

    def search(
        self, query_vector: list[float], repo_id: str = None, top_k: int = 10
    ) -> list[dict]:
        """Search for similar chunks."""
        collection = self._get_collection()
        if collection is None:
            return []

        try:
            results = collection.query(
                query_embeddings=[query_vector],
                n_results=top_k,
                where={"repo_id": repo_id} if repo_id else None,
                include=["metadatas", "documents", "distances"],
            )

            search_results = []
            if results and results.get("ids") and results["ids"][0]:
                for i, chunk_id in enumerate(results["ids"][0]):
                    search_results.append(
                        {
                            "id": chunk_id,
                            "chunk_text": results["documents"][0][i]
                            if results.get("documents")
                            else "",
                            "file_path": results["metadatas"][0][i].get(
                                "file_path", ""
                            ),
                            "repo_id": results["metadatas"][0][i].get("repo_id", ""),
                            "symbol_name": results["metadatas"][0][i].get(
                                "symbol_name", ""
                            ),
                            "start_line": results["metadatas"][0][i].get(
                                "start_line", 0
                            ),
                            "end_line": results["metadatas"][0][i].get("end_line", 0),
                            "distance": results["distances"][0][i]
                            if results.get("distances")
                            else 0.0,
                        }
                    )

            return search_results
        except Exception:
            return []

    def delete_by_repo(self, repo_id: str) -> None:
        """Delete all chunks for a repository."""
        collection = self._get_collection()
        if collection is None:
            return

        try:
            results = collection.get(where={"repo_id": repo_id})
            if results and results.get("ids"):
                collection.delete(ids=results["ids"])
        except Exception:
            pass

    def delete_by_file(self, file_path: str, repo_id: str) -> None:
        """Delete chunks for a specific file."""
        collection = self._get_collection()
        if collection is None:
            return

        try:
            results = collection.get(where={"file_path": file_path, "repo_id": repo_id})
            if results and results.get("ids"):
                collection.delete(ids=results["ids"])
        except Exception:
            pass


class EmbeddingGenerator:
    """Generate embeddings using sentence transformers."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        normalize_embeddings: bool = True,
    ):
        self.model_name = model_name
        self.normalize_embeddings = normalize_embeddings
        self._model = None
        self._model_load_failed = False
        self._model_lock = Lock()

    def _get_model(self):
        """Lazy load the model."""
        if self._model_load_failed:
            return None
        if self._model is None:
            with self._model_lock:
                if self._model is None and not self._model_load_failed:
                    try:
                        from sentence_transformers import SentenceTransformer

                        # Silence verbose third-party load reports (e.g. UNEXPECTED key tables).
                        with _silence_output():
                            self._model = SentenceTransformer(
                                self.model_name, local_files_only=True
                            )
                    except ImportError:
                        self._model_load_failed = True
                    except Exception:
                        self._model_load_failed = True
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for texts."""
        model = self._get_model()
        if model is None:
            return [[0.0] * 384 for _ in texts]
        with self._model_lock:
            with _silence_output():
                embeddings = model.encode(
                    texts, normalize_embeddings=self.normalize_embeddings
                )

        return embeddings.tolist()

    def embed_single(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        return self.embed([text])[0]

    def get_embedding_dimension(self) -> int:
        """Return embedding vector dimension for the active model."""
        model = self._get_model()
        if model is None:
            return 384

        get_dim = getattr(model, "get_sentence_embedding_dimension", None)
        if callable(get_dim):
            dim = get_dim()
            if isinstance(dim, int) and dim > 0:
                return dim

        config = getattr(model, "config", None)
        hidden_size = getattr(config, "hidden_size", None)
        if isinstance(hidden_size, int) and hidden_size > 0:
            return hidden_size

        return len(self.embed_single("dimension_probe"))
