"""Tests for storage modules."""

import pytest
import tempfile
import sys
import types
from pathlib import Path
from storage.database import MetadataStore
from storage.repo import RepoOperations
from storage.files import FileOperations
from storage.symbols import SymbolOperations
from storage.vectorstore import EmbeddingGenerator


@pytest.fixture
def temp_db():
    """Create a temporary database."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        yield db_path


@pytest.fixture
def metadata_store(temp_db):
    """Create a metadata store with temporary database."""
    return MetadataStore(temp_db)


class TestMetadataStore:
    """Test MetadataStore operations."""

    def test_upsert_repo(self, metadata_store):
        """Test inserting/updating a repository."""
        metadata_store.upsert_repo("repo1", "/path/to/repo", "test-repo")

        repo = metadata_store.get_repo("repo1")
        assert repo is not None
        assert repo["repo_id"] == "repo1"
        assert repo["path"] == "/path/to/repo"
        assert repo["name"] == "test-repo"

    def test_upsert_repo_duplicate(self, metadata_store):
        """Test updating existing repository."""
        metadata_store.upsert_repo("repo1", "/path/to/repo", "test-repo")
        metadata_store.upsert_repo("repo1", "/new/path", "updated-name")

        repo = metadata_store.get_repo("repo1")
        assert repo["path"] == "/new/path"
        assert repo["name"] == "updated-name"

    def test_list_repos(self, metadata_store):
        """Test listing repositories."""
        metadata_store.upsert_repo("repo1", "/path1", "repo1")
        metadata_store.upsert_repo("repo2", "/path2", "repo2")

        repos = metadata_store.list_repos()
        assert len(repos) == 2

    def test_upsert_file(self, metadata_store):
        """Test inserting/updating a file."""
        metadata_store.upsert_repo("repo1", "/path", "test")

        file_id = metadata_store.upsert_file(
            "repo1", "src/main.py", "abc123", "python", 1000
        )
        assert file_id > 0

        file_info = metadata_store.get_file("repo1", "src/main.py")
        assert file_info is not None
        assert file_info["content_hash"] == "abc123"
        assert file_info["language"] == "python"

    def test_upsert_symbol(self, metadata_store):
        """Test inserting a symbol."""
        metadata_store.upsert_repo("repo1", "/path", "test")
        file_id = metadata_store.upsert_file(
            "repo1", "src/main.py", "abc", "python", 100
        )

        sym_id = metadata_store.upsert_symbol(
            file_id,
            "test_func",
            "function",
            1,
            10,
            "def test_func():",
            "def test_func():\n    pass",
        )
        assert sym_id > 0

    def test_find_symbol(self, metadata_store):
        """Test finding symbols by name."""
        metadata_store.upsert_repo("repo1", "/path", "test")
        file_id = metadata_store.upsert_file(
            "repo1", "src/main.py", "abc", "python", 100
        )
        metadata_store.upsert_symbol(
            file_id,
            "my_function",
            "function",
            1,
            10,
            "def my_function():",
            "def my_function():\n    pass",
        )

        symbols = metadata_store.find_symbol("my_function", "repo1")
        assert len(symbols) == 1
        assert symbols[0]["name"] == "my_function"

    def test_upsert_reference(self, metadata_store):
        """Test inserting symbol reference."""
        metadata_store.upsert_repo("repo1", "/path", "test")
        file_id = metadata_store.upsert_file(
            "repo1", "src/main.py", "abc", "python", 100
        )

        sym1_id = metadata_store.upsert_symbol(
            file_id,
            "caller",
            "function",
            1,
            5,
            "def caller():",
            "def caller():\n    pass",
        )
        sym2_id = metadata_store.upsert_symbol(
            file_id,
            "callee",
            "function",
            7,
            10,
            "def callee():",
            "def callee():\n    pass",
        )

        metadata_store.upsert_reference(sym1_id, sym2_id, "call")

        refs_to = metadata_store.get_references_to(sym2_id)
        assert len(refs_to) == 1
        assert refs_to[0]["name"] == "caller"

    def test_delete_file(self, metadata_store):
        """Test deleting a file."""
        metadata_store.upsert_repo("repo1", "/path", "test")
        metadata_store.upsert_file("repo1", "src/main.py", "abc", "python", 100)

        metadata_store.delete_file("repo1", "src/main.py")

        file_info = metadata_store.get_file("repo1", "src/main.py")
        assert file_info is None

    def test_delete_repo(self, metadata_store):
        """Test deleting a repository."""
        metadata_store.upsert_repo("repo1", "/path", "test")
        metadata_store.upsert_file("repo1", "src/main.py", "abc", "python", 100)

        metadata_store.delete_repo("repo1")

        repo = metadata_store.get_repo("repo1")
        assert repo is None

    def test_index_job_and_task_lifecycle(self, metadata_store):
        """Test persistent job, file-task, and chunk-task state."""
        metadata_store.upsert_repo("repo1", "/path", "test")
        job_id = metadata_store.create_index_job("repo1")
        file_task_id = metadata_store.create_file_task(
            job_id, "repo1", "src/main.py", "hash1", "python"
        )
        metadata_store.update_file_task_status(file_task_id, "processing")
        metadata_store.update_file_task_status(file_task_id, "done")

        chunk_task_id = metadata_store.create_chunk_task(
            job_id=job_id,
            file_id=1,
            chunk_hash="chunk-hash",
            chunk_text="def hello(): pass",
            start_line=1,
            end_line=1,
            symbol_id=None,
            embedding_model="test-model",
        )
        metadata_store.update_chunk_task_status(chunk_task_id, "vector_pending")
        metadata_store.update_chunk_task_status(
            chunk_task_id, "done", embedding_id="emb-1"
        )
        metadata_store.complete_index_job(job_id)

        jobs = metadata_store.list_index_jobs("repo1")
        file_tasks = metadata_store.get_file_tasks(job_id)
        chunk_tasks = metadata_store.get_chunk_tasks(job_id)

        assert jobs[0]["status"] == "completed"
        assert file_tasks[0]["status"] == "done"
        assert chunk_tasks[0]["status"] == "done"
        assert chunk_tasks[0]["embedding_id"] == "emb-1"

    def test_embedding_cache_round_trip(self, metadata_store):
        """Test chunk-hash embedding cache reuse."""
        metadata_store.put_embedding_cache(
            chunk_hash="chunk-hash",
            embedding_model="test-model",
            vector=[0.1, 0.2, 0.3],
        )

        cached = metadata_store.get_embedding_cache("chunk-hash", "test-model")

        assert cached is not None
        assert cached["chunk_hash"] == "chunk-hash"
        assert cached["embedding_model"] == "test-model"
        assert cached["vector"] == [0.1, 0.2, 0.3]


class TestRepoOperations:
    """Test RepoOperations."""

    def test_upsert_get_list(self, temp_db):
        """Test basic CRUD operations."""
        store = MetadataStore(temp_db)

        store.upsert_repo("r1", "/p", "n")
        assert store.get_repo("r1")["path"] == "/p"
        assert len(store.list_repos()) == 1


class TestFileOperations:
    """Test FileOperations."""

    def test_file_crud(self, temp_db):
        """Test file operations."""
        store = MetadataStore(temp_db)
        store.upsert_repo("r1", "/p", "n")

        fid = store.upsert_file("r1", "f.py", "h", "python", 100)
        assert store.get_file("r1", "f.py")["content_hash"] == "h"


class TestSymbolOperations:
    """Test SymbolOperations."""

    def test_symbol_crud(self, temp_db):
        """Test symbol operations."""
        store = MetadataStore(temp_db)
        store.upsert_repo("r1", "/p", "n")
        fid = store.upsert_file("r1", "f.py", "h", "python", 100)

        sid = store.upsert_symbol(fid, "foo", "function", 1, 5, "foo()", "foo()")
        symbols = store.get_symbols_by_file(fid)

        assert len(symbols) == 1
        assert symbols[0]["name"] == "foo"


class TestEmbeddingGenerator:
    """Test embedding generator behavior."""

    def test_suppresses_noisy_model_load_output(self, monkeypatch, capsys):
        """Model load reports should not leak to user-facing output."""

        class FakeSentenceTransformer:
            def __init__(self, model_name, **kwargs):
                print("BertModel LOAD REPORT")
                print("embeddings.position_ids | UNEXPECTED")
                self.last_encode_kwargs = {}

            def encode(self, texts, **kwargs):
                print("encoding progress...")
                self.last_encode_kwargs = kwargs

                class _Encoded:
                    def tolist(self):
                        return [[0.0] * 384 for _ in texts]

                return _Encoded()

            def get_sentence_embedding_dimension(self):
                return 768

        monkeypatch.setitem(
            sys.modules,
            "sentence_transformers",
            types.SimpleNamespace(SentenceTransformer=FakeSentenceTransformer),
        )

        generator = EmbeddingGenerator("fake-model")
        vector = generator.embed_single("hello")
        captured = capsys.readouterr()

        assert len(vector) == 384
        assert captured.out == ""
        assert captured.err == ""
        assert generator._model.last_encode_kwargs["normalize_embeddings"] is True
        assert generator.get_embedding_dimension() == 768

    def test_falls_back_to_zero_vectors_when_model_load_fails(self, monkeypatch):
        """Offline or broken model loads should not crash indexing."""

        class FailingSentenceTransformer:
            def __init__(self, model_name):
                raise RuntimeError("model init failed")

        monkeypatch.setitem(
            sys.modules,
            "sentence_transformers",
            types.SimpleNamespace(SentenceTransformer=FailingSentenceTransformer),
        )

        generator = EmbeddingGenerator("fake-model")

        vectors = generator.embed(["hello", "world"])

        assert vectors == [[0.0] * 384, [0.0] * 384]
