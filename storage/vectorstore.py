"""Vector store using LanceDB."""

from pathlib import Path
from typing import Optional
import uuid


class VectorStore:
    """LanceDB-based vector store for embeddings."""

    def __init__(self, store_path: Path):
        self.store_path = store_path
        self._table = None
        self._init_store()

    def _init_store(self):
        """Initialize the vector store."""
        try:
            import lancedb

            self.db = lancedb.connect(str(self.store_path))
        except ImportError:
            self.db = None

    def _get_table(self, table_name: str = "chunks"):
        """Get or create a table."""
        if self.db is None:
            return None

        try:
            return self.db.open_table(table_name)
        except Exception:
            import lancedb

            schema = lancedb.Schema(
                {
                    "id": lancedb.DataType.string(),
                    "chunk_text": lancedb.DataType.string(),
                    "file_path": lancedb.DataType.string(),
                    "repo_id": lancedb.DataType.string(),
                    "symbol_name": lancedb.DataType.string(),
                    "start_line": lancedb.DataType.int32(),
                    "end_line": lancedb.DataType.int32(),
                    "vector": lancedb.DataType.vector(384),
                }
            )
            return self.db.create_table(table_name, schema=schema)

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
        if self.db is None:
            return ""

        table = self._get_table()
        if table is None:
            return ""

        chunk_id = str(uuid.uuid4())
        table.add(
            [
                {
                    "id": chunk_id,
                    "chunk_text": chunk_text,
                    "file_path": file_path,
                    "repo_id": repo_id,
                    "symbol_name": symbol_name or "",
                    "start_line": start_line,
                    "end_line": end_line,
                    "vector": vector,
                }
            ]
        )
        return chunk_id

    def search(
        self, query_vector: list[float], repo_id: str = None, top_k: int = 10
    ) -> list[dict]:
        """Search for similar chunks."""
        if self.db is None:
            return []

        table = self._get_table()
        if table is None:
            return []

        try:
            results = (
                table.search(query_vector, vector_column_name="vector")
                .limit(top_k)
                .where(f"repo_id = '{repo_id}'" if repo_id else "")
                .to_list()
            )

            return [
                {
                    "id": r["id"],
                    "chunk_text": r["chunk_text"],
                    "file_path": r["file_path"],
                    "repo_id": r["repo_id"],
                    "symbol_name": r["symbol_name"],
                    "start_line": r["start_line"],
                    "end_line": r["end_line"],
                    "distance": r["_distance"],
                }
                for r in results
            ]
        except Exception:
            return []

    def delete_by_repo(self, repo_id: str) -> None:
        """Delete all chunks for a repository."""
        if self.db is None:
            return

        table = self._get_table()
        if table is None:
            return

        try:
            table.delete(f"repo_id = '{repo_id}'")
        except Exception:
            pass

    def delete_by_file(self, file_path: str, repo_id: str) -> None:
        """Delete chunks for a specific file."""
        if self.db is None:
            return

        table = self._get_table()
        if table is None:
            return

        try:
            table.delete(f"file_path = '{file_path}' AND repo_id = '{repo_id}'")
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
