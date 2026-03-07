"""Tests for main indexer module."""

import pytest
import tempfile
import os
from pathlib import Path
from config import Config
from indexer.indexer import CodeIndexer


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def indexer(temp_dir):
    """Create an indexer with temporary storage."""
    config = Config(
        db_path=temp_dir / "test.db",
        vector_store_path=temp_dir / "vectors",
        watch_enabled=False,
    )
    return CodeIndexer(config)


@pytest.fixture
def indexer_with_workers(temp_dir):
    """Create an indexer that uses worker threads."""
    config = Config(
        db_path=temp_dir / "test-workers.db",
        vector_store_path=temp_dir / "vectors-workers",
        watch_enabled=False,
        indexing_workers=2,
    )
    return CodeIndexer(config)


@pytest.fixture
def sample_repo(temp_dir):
    """Create a sample repository structure."""
    repo_path = temp_dir / "sample_repo"
    repo_path.mkdir()

    # Create Python files
    (repo_path / "main.py").write_text('''
def hello():
    """A greeting function."""
    print("Hello, World!")

def goodbye():
    """A farewell function."""
    print("Goodbye!")
    
class Greeter:
    def __init__(self, name):
        self.name = name
    
    def greet(self):
        return f"Hello, {self.name}"
''')

    (repo_path / "utils.py").write_text("""
def add(a, b):
    return a + b

def multiply(a, b):
    return a * b
""")

    # Create a subdirectory with a file
    (repo_path / "sub").mkdir()
    (repo_path / "sub" / "helper.py").write_text("""
def helper():
    pass
""")

    return repo_path


@pytest.fixture
def sample_repo_with_imports(temp_dir):
    """Create a repository with explicit imports and function calls."""
    repo_path = temp_dir / "repo_with_imports"
    repo_path.mkdir()

    (repo_path / "utils.py").write_text(
        """
def add(a, b):
    return a + b
"""
    )
    (repo_path / "main.py").write_text(
        """
import os
from utils import add

def caller():
    return add(1, 2)
"""
    )
    return repo_path


class TestCodeIndexer:
    """Test CodeIndexer."""

    def test_index_repo(self, indexer, sample_repo):
        """Test indexing a repository."""
        stats = indexer.index_repo(sample_repo)

        assert stats["files_indexed"] >= 2
        assert stats["symbols_extracted"] >= 3
        assert stats["chunks_created"] >= 1

    def test_list_repos(self, indexer, sample_repo):
        """Test listing repositories."""
        indexer.index_repo(sample_repo)

        repos = indexer.list_repos()
        assert len(repos) >= 1

    def test_find_symbol(self, indexer, sample_repo):
        """Test finding a symbol."""
        indexer.index_repo(sample_repo)

        symbols = indexer.find_symbol("hello")
        assert isinstance(symbols, list)
        assert any(symbol["name"] == "hello" for symbol in symbols)

    def test_find_symbol_accepts_repo_name(self, indexer, sample_repo):
        """Test finding a symbol when repo name is provided."""
        repo_name = "sample_repo_named"
        indexer.index_repo(sample_repo, repo_name=repo_name)

        symbols = indexer.find_symbol("hello", repo_id=repo_name)
        assert isinstance(symbols, list)
        assert any(symbol["name"] == "hello" for symbol in symbols)

    def test_search_semantic(self, indexer, sample_repo):
        """Test semantic search."""
        indexer.index_repo(sample_repo)

        results = indexer.search_semantic("greeting", top_k=5)
        # May be empty if embeddings not available, but shouldn't error

    def test_search_code_falls_back_to_keyword_when_semantic_empty(
        self, indexer, sample_repo
    ):
        """Hybrid search should use text fallback when semantic search has no hits."""
        indexer.index_repo(sample_repo)
        indexer.vector_store.search = lambda *_args, **_kwargs: []

        results = indexer.search_code("hello", top_k=5)

        assert isinstance(results, list)
        assert len(results) >= 1
        assert results[0].get("match_type") in {"grep", "keyword"}

    def test_search_code_prefers_cli_text_fallback(self, indexer, sample_repo):
        """CLI text fallback should be used before DB keyword fallback."""
        indexer.index_repo(sample_repo)
        indexer.vector_store.search = lambda *_args, **_kwargs: []
        indexer.search_engine._search_text_fallback = lambda *_args, **_kwargs: [
            {
                "id": "text:/tmp/sample.py:1",
                "chunk_text": "hello world",
                "file_path": "/tmp/sample.py",
                "repo_id": "repo",
                "symbol_name": "",
                "start_line": 1,
                "end_line": 1,
                "distance": None,
                "match_type": "grep",
            }
        ]

        results = indexer.search_code("hello", top_k=5)

        assert isinstance(results, list)
        assert len(results) == 1
        assert results[0]["match_type"] == "grep"

    def test_index_file_respects_skip_rules(self, indexer, sample_repo):
        """Single-file indexing should honor skip filters used by repo indexing."""
        generated_file = sample_repo / "bundle.min.js"
        generated_file.write_text("console.log('generated')")

        stats = indexer.index_file(sample_repo, generated_file)
        repo_id = indexer._generate_repo_id(sample_repo)
        file_info = indexer.db.get_file(repo_id, str(generated_file))

        assert stats == {"symbols": 0, "chunks": 0}
        assert file_info is None

    def test_search_semantic_accepts_repo_name(self, indexer, sample_repo):
        """Test semantic search when repo name is provided."""
        repo_name = "sample_repo_named"
        indexer.index_repo(sample_repo, repo_name=repo_name)

        results = indexer.search_semantic("greeting", repo_id=repo_name, top_k=5)
        assert isinstance(results, list)

    def test_delete_repo(self, indexer, sample_repo):
        """Test deleting a repository."""
        indexer.index_repo(sample_repo)
        repo_id = indexer._generate_repo_id(sample_repo)

        indexer.delete_repo(repo_id)

        repos = indexer.list_repos()
        assert not any(r["repo_id"] == repo_id for r in repos)

    def test_delete_repo_accepts_repo_name(self, indexer, sample_repo):
        """Test deleting a repository by name."""
        repo_name = "sample_repo_named"
        indexer.index_repo(sample_repo, repo_name=repo_name)

        indexer.delete_repo(repo_name)

        repos = indexer.list_repos()
        assert not any(r["name"] == repo_name for r in repos)

    def test_generate_repo_id(self, indexer, sample_repo):
        """Test repository ID generation."""
        repo_id = indexer._generate_repo_id(sample_repo)

        assert isinstance(repo_id, str)
        assert len(repo_id) > 0

    def test_idempotent_indexing(self, indexer, sample_repo):
        """Test that re-indexing same file is handled."""
        indexer.index_repo(sample_repo)

        # Re-index should not fail
        stats = indexer.index_repo(sample_repo)

        assert stats["files_indexed"] >= 0

    def test_shutdown(self, indexer, sample_repo):
        """Test shutdown cleans up watchers."""
        indexer.index_repo(sample_repo)

        # Should not raise
        indexer.shutdown()

        assert len(indexer._watchers) == 0

    def test_get_files_to_index_no_duplicates_and_respects_include_patterns(
        self, indexer, sample_repo
    ):
        """Test file discovery returns unique files and only included patterns."""
        (sample_repo / "README.txt").write_text("ignore me")

        files = list(indexer._get_files_to_index(sample_repo))
        file_set = set(files)

        assert len(files) == len(file_set)
        assert all(file_path.suffix == ".py" for file_path in files)

    def test_index_repo_with_workers(self, indexer_with_workers, sample_repo):
        """Test indexing with queue-based worker threads."""
        stats = indexer_with_workers.index_repo(sample_repo)
        assert stats["files_indexed"] >= 2

    def test_get_dependencies_falls_back_to_source_parse(
        self, indexer, sample_repo_with_imports
    ):
        """Dependencies should be inferred even if import symbols are missing."""
        indexer.index_repo(sample_repo_with_imports)
        repo_id = indexer._generate_repo_id(sample_repo_with_imports)
        deps = indexer.get_dependencies(str(sample_repo_with_imports / "main.py"), repo_id)

        names = {dep["name"] for dep in deps}
        assert "os" in names
        assert "utils" in names or "add" in names

    def test_get_references_falls_back_to_symbol_body(
        self, indexer, sample_repo_with_imports
    ):
        """References should be inferred from symbol content when reference table is empty."""
        indexer.index_repo(sample_repo_with_imports)
        repo_id = indexer._generate_repo_id(sample_repo_with_imports)
        add_symbol = indexer.find_symbol("add", repo_id=repo_id)[0]
        refs = indexer.get_references(add_symbol["id"])

        assert any(item["name"] == "caller" for item in refs["to"])

    def test_index_repo_persists_ast_call_references(
        self, indexer, sample_repo_with_imports
    ):
        """AST extraction should persist call references when parser captures them."""
        indexer.index_repo(sample_repo_with_imports)
        repo_id = indexer._generate_repo_id(sample_repo_with_imports)
        add_symbol = indexer.find_symbol("add", repo_id=repo_id)[0]
        refs_to_add = indexer.db.get_references_to(add_symbol["id"])

        assert any(item["name"] == "caller" for item in refs_to_add)

    def test_get_call_graph_falls_back_to_inferred_references(
        self, indexer, sample_repo_with_imports
    ):
        """Call graph should include inferred callers when explicit edges are unavailable."""
        indexer.index_repo(sample_repo_with_imports)
        repo_id = indexer._generate_repo_id(sample_repo_with_imports)
        add_symbol = indexer.find_symbol("add", repo_id=repo_id)[0]
        caller_symbol = indexer.find_symbol("caller", repo_id=repo_id)[0]
        graph = indexer.get_call_graph(add_symbol["id"], depth=2)

        assert add_symbol["id"] in graph
        assert caller_symbol["id"] in graph[add_symbol["id"]]["called_by"]

    def test_index_repo_batches_embeddings(self, temp_dir, sample_repo):
        """Semantic indexing should batch chunk embeddings."""
        config = Config(
            db_path=temp_dir / "test-batch.db",
            vector_store_path=temp_dir / "vectors-batch",
            watch_enabled=False,
            indexing_workers=2,
        )
        config.chunk_size = 20
        config.chunk_overlap = 5
        config.embedding_batch_size = 2
        config.embedding_workers = 1

        indexer = CodeIndexer(config)
        batch_sizes = []
        added_batches = []

        def fake_embed(texts):
            batch_sizes.append(len(texts))
            return [[0.0] * 4 for _ in texts]

        def fake_add_chunks(items):
            added_batches.append(len(items))
            return [f"id-{i}" for i, _ in enumerate(items)]

        indexer.embedding_generator.embed = fake_embed
        indexer.vector_store.add_chunks = fake_add_chunks

        stats = indexer.index_repo(sample_repo)

        assert stats["chunks_created"] > 2
        assert any(size > 1 for size in batch_sizes)
        assert any(size > 1 for size in added_batches)

    def test_index_repo_persists_job_state_and_reuses_embedding_cache(
        self, temp_dir, sample_repo
    ):
        """Re-index should reuse chunk embeddings from persistent cache."""
        config = Config(
            db_path=temp_dir / "test-jobs.db",
            vector_store_path=temp_dir / "vectors-jobs",
            watch_enabled=False,
            indexing_workers=2,
        )
        config.embedding_batch_size = 8
        config.embedding_workers = 1

        indexer = CodeIndexer(config)
        embed_calls = []

        def fake_embed(texts):
            embed_calls.append(list(texts))
            return [[0.0] * 4 for _ in texts]

        indexer.embedding_generator.embed = fake_embed
        indexer.vector_store.add_chunks = (
            lambda items: [f"id-{i}" for i, _ in enumerate(items)]
        )

        first_stats = indexer.index_repo(sample_repo)
        second_stats = indexer.index_repo(sample_repo)

        jobs = indexer.db.list_index_jobs(indexer._generate_repo_id(sample_repo))
        all_chunk_tasks = []
        for job in jobs:
            all_chunk_tasks.extend(indexer.db.get_chunk_tasks(job["id"]))

        assert first_stats["chunks_created"] >= 1
        assert second_stats["chunks_created"] >= 0
        assert len(embed_calls) >= 1
        assert jobs[0]["status"] == "completed"
        assert any(task["status"] == "done" for task in all_chunk_tasks)

        embed_call_count_after_first_two_runs = len(embed_calls)
        indexer.index_repo(sample_repo)
        assert len(embed_calls) == embed_call_count_after_first_two_runs


class TestShouldExclude:
    """Test file exclusion logic."""

    @pytest.fixture
    def indexer_with_config(self, temp_dir):
        """Create indexer with test config."""
        config = Config(
            db_path=temp_dir / "db",
            vector_store_path=temp_dir / "vectors",
            excluded_patterns=[".git", "node_modules", "__pycache__", "test"],
        )
        return CodeIndexer(config)

    def test_exclude_git(self, indexer_with_config):
        """Test .git directory is excluded."""
        assert indexer_with_config._should_exclude(Path(".git/config"))

    def test_exclude_node_modules(self, indexer_with_config):
        """Test node_modules is excluded."""
        assert indexer_with_config._should_exclude(Path("project/node_modules/pkg"))

    def test_exclude_pycache(self, indexer_with_config):
        """Test __pycache__ is excluded."""
        assert indexer_with_config._should_exclude(Path("pkg/__pycache__/module.pyc"))

    def test_include_source(self, indexer_with_config):
        """Test source files are included."""
        assert not indexer_with_config._should_exclude(Path("src/main.py"))
        assert not indexer_with_config._should_exclude(Path("lib/utils.go"))
