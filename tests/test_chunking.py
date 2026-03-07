"""Tests for chunking module."""

import pytest
from pathlib import Path
from indexer.chunking import ChunkGenerator, chunk_code, CodeChunk


class TestChunkGenerator:
    """Test ChunkGenerator."""

    @pytest.fixture
    def generator(self):
        """Create a chunk generator."""
        return ChunkGenerator(chunk_size=100, chunk_overlap=20)

    def test_chunk_by_symbols(self, generator):
        """Test chunking by symbol boundaries."""
        code = """def foo():
    pass

def bar():
    pass
"""

        class MockSymbol:
            def __init__(self, name, start, end):
                self.name = name
                self.start_line = start
                self.end_line = end
                self.symbol_type = "function"

        symbols = [MockSymbol("foo", 1, 2), MockSymbol("bar", 4, 5)]

        chunks = generator.chunk_file(code, symbols)

        assert len(chunks) >= 1

    def test_chunk_by_lines(self, generator):
        """Test fallback chunking by lines."""
        code = "line " * 50 + "\n"  # Create enough content

        chunks = generator.chunk_file(code, None)

        assert len(chunks) >= 1
        assert chunks[0].start_line == 1

    def test_empty_content(self, generator):
        """Test chunking empty content."""
        chunks = generator.chunk_file("", [])

        assert chunks == []

    def test_split_large_chunk(self, generator):
        """Test splitting a large chunk."""
        # Create simple multi-line code
        lines = ["line " + str(i) + "\n" for i in range(30)]
        large_code = "".join(lines)

        chunks = generator._split_large_chunk(large_code, 1, 30, "big_func", "function")

        # Should create multiple chunks with overlap
        assert len(chunks) >= 2
        """Test splitting a large chunk."""
        # Create code with multiple lines to trigger splitting
        lines = ["line " + "x" * 50 + "\n" for _ in range(20)]
        large_code = "".join(lines)

        class MockSymbol:
            def __init__(self):
                self.name = "big_func"
                self.start_line = 1
                self.end_line = 20
                self.symbol_type = "function"

        chunks = generator._split_large_chunk(large_code, 1, 20, "big_func", "function")

        # With chunk_size=100, this should create multiple chunks
        assert len(chunks) >= 1

    def test_chunk_by_lines_does_not_degenerate_to_line_step(self):
        """Character overlap should not create one-line progress windows."""
        generator = ChunkGenerator(chunk_size=1000, chunk_overlap=300)
        lines = [("x" * 80) + "\n" for _ in range(200)]
        code = "".join(lines)

        chunks = generator.chunk_file(code, None)

        # Should stay near chunk-size windows, not hundreds of sliding chunks.
        assert len(chunks) < 60


class TestCodeChunk:
    """Test CodeChunk dataclass."""

    def test_creation(self):
        """Test creating a CodeChunk."""
        chunk = CodeChunk(
            text="def foo():\n    pass",
            start_line=1,
            end_line=2,
            symbol_name="foo",
            symbol_type="function",
        )

        assert chunk.text == "def foo():\n    pass"
        assert chunk.start_line == 1
        assert chunk.end_line == 2
        assert chunk.symbol_name == "foo"
        assert chunk.symbol_type == "function"

    def test_without_symbol(self):
        """Test creating a chunk without symbol info."""
        chunk = CodeChunk(
            text="some code",
            start_line=1,
            end_line=1,
            symbol_name=None,
            symbol_type=None,
        )

        assert chunk.symbol_name is None
        assert chunk.symbol_type is None


class TestChunkCode:
    """Test chunk_code convenience function."""

    def test_basic(self):
        """Test basic chunking."""
        code = "def test():\n    pass"

        chunks = chunk_code(code, Path("test.py"))

        assert isinstance(chunks, list)
