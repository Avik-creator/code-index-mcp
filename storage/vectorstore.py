"""Vector store using ChromaDB."""

from pathlib import Path
from typing import Optional
import uuid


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

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self.model_name = model_name
        self._model = None

    def _get_model(self):
        """Lazy load the model."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name)
            except ImportError:
                pass
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for texts."""
        model = self._get_model()
        if model is None:
            return [[0.0] * 384 for _ in texts]
        return model.encode(texts).tolist()

    def embed_single(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        return self.embed([text])[0]
