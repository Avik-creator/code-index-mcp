"""Tests for AST extraction module."""

import pytest
from pathlib import Path
from indexer.ast_extractor import ASTExtractor, detect_language, ExtractedSymbol


class TestDetectLanguage:
    """Test language detection."""

    def test_python(self):
        """Test Python detection."""
        assert detect_language(Path("test.py")) == "python"

    def test_javascript(self):
        """Test JavaScript detection."""
        assert detect_language(Path("test.js")) == "javascript"

    def test_typescript(self):
        """Test TypeScript detection."""
        assert detect_language(Path("test.ts")) == "typescript"
        assert detect_language(Path("test.tsx")) == "typescript"

    def test_go(self):
        """Test Go detection."""
        assert detect_language(Path("test.go")) == "go"

    def test_rust(self):
        """Test Rust detection."""
        assert detect_language(Path("test.rs")) == "rust"

    def test_unknown(self):
        """Test unknown extension."""
        assert detect_language(Path("test.xyz")) is None


class TestASTExtractor:
    """Test AST extraction."""

    @pytest.fixture
    def extractor(self):
        """Create an AST extractor."""
        return ASTExtractor()

    def test_extract_python_function(self, extractor):
        """Test extracting a Python function."""
        code = '''
def hello_world():
    """A greeting function."""
    print("Hello, World!")
'''
        file_path = Path("test.py")
        symbols, refs = extractor.extract(file_path, code)

        assert isinstance(symbols, list)
        assert isinstance(refs, list)
        assert any(s.name == "hello_world" for s in symbols)

    def test_extract_python_class(self, extractor):
        """Test extracting a Python class."""
        code = """
class User:
    def __init__(self, name):
        self.name = name
    
    def greet(self):
        return f"Hello, {self.name}"
"""
        file_path = Path("test.py")
        symbols, refs = extractor.extract(file_path, code)

        assert isinstance(symbols, list)
        assert any(s.name == "User" for s in symbols)

    def test_extract_empty_file(self, extractor):
        """Test extracting from empty file."""
        symbols, refs = extractor.extract(Path("test.py"), "")

        assert symbols == []
        assert refs == []

    def test_extract_unsupported_language(self, extractor):
        """Test extracting from unsupported language."""
        code = "some random code"
        symbols, refs = extractor.extract(Path("test.xyz"), code)

        assert symbols == []
        assert refs == []

    def test_extract_typescript_symbols(self, extractor):
        """Test extracting TypeScript class/function symbols."""
        code = """
export class MyMCP {
  run() {
    return 1;
  }
}

export function memorySearch(query: string) {
  return query.length;
}
"""
        symbols, refs = extractor.extract(Path("test.ts"), code)
        names = {s.name for s in symbols}

        assert "MyMCP" in names
        assert "memorySearch" in names


class TestExtractedSymbol:
    """Test ExtractedSymbol dataclass."""

    def test_creation(self):
        """Test creating an ExtractedSymbol."""
        sym = ExtractedSymbol(
            name="test_func",
            symbol_type="function",
            start_line=1,
            end_line=10,
            signature="def test_func():",
            full_content="def test_func():\n    pass",
            children=[],
        )

        assert sym.name == "test_func"
        assert sym.symbol_type == "function"
        assert sym.start_line == 1
        assert sym.end_line == 10
