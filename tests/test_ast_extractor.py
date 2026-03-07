"""Tests for AST extraction module."""

from pathlib import Path

from indexer.ast_extractor import ASTExtractor, ExtractedSymbol, detect_language


class TestDetectLanguage:
    """Test language detection."""

    def test_python(self):
        assert detect_language(Path("test.py")) == "python"

    def test_javascript(self):
        assert detect_language(Path("test.js")) == "javascript"

    def test_typescript(self):
        assert detect_language(Path("test.ts")) == "typescript"
        assert detect_language(Path("test.tsx")) == "tsx"

    def test_go(self):
        assert detect_language(Path("test.go")) == "go"

    def test_rust(self):
        assert detect_language(Path("test.rs")) == "rust"

    def test_unknown(self):
        assert detect_language(Path("test.xyz")) is None


class TestASTExtractor:
    """Test AST extraction."""

    def test_available_languages(self):
        extractor = ASTExtractor()
        availability = extractor.available_languages()

        for language in (
            "python",
            "javascript",
            "typescript",
            "tsx",
            "go",
            "rust",
            "java",
            "c",
            "cpp",
            "csharp",
            "ruby",
            "php",
            "kotlin",
            "swift",
            "scala",
            "lua",
            "bash",
            "sql",
            "yaml",
            "json",
            "toml",
            "markdown",
        ):
            assert availability[language] is True

    def test_extract_python_function(self):
        extractor = ASTExtractor()
        code = '''
def hello_world():
    """A greeting function."""
    print("Hello, World!")
'''
        symbols, refs = extractor.extract(Path("test.py"), code)

        assert any(
            s.name == "hello_world" and s.symbol_type == "function" for s in symbols
        )
        assert any(r.to_name == "print" and r.reference_type == "call" for r in refs)
        assert any(r.from_name == "hello_world" and r.to_name == "print" for r in refs)

    def test_extract_python_class(self):
        extractor = ASTExtractor()
        code = """
class User:
    def __init__(self, name):
        self.name = name

    def greet(self):
        return f"Hello, {self.name}"
"""
        symbols, _ = extractor.extract(Path("test.py"), code)
        names = {s.name for s in symbols}

        assert "User" in names
        assert "greet" in names

    def test_extract_typescript_symbols(self):
        extractor = ASTExtractor()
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
        symbols, _ = extractor.extract(Path("test.ts"), code)
        names = {s.name for s in symbols}

        assert "MyMCP" in names
        assert "memorySearch" in names

    def test_extract_csharp_symbols(self):
        extractor = ASTExtractor()
        code = """
public class Greeter {
    public void Hello() {}
}
"""
        symbols, _ = extractor.extract(Path("test.cs"), code)
        names = {s.name for s in symbols}

        assert "Greeter" in names
        assert "Hello" in names

    def test_extract_yaml_keys(self):
        extractor = ASTExtractor()
        code = """
root:
  child: 1
"""
        symbols, _ = extractor.extract(Path("test.yaml"), code)
        names = {s.name for s in symbols}

        assert "root" in names
        assert "child" in names

    def test_extract_markdown_headings(self):
        extractor = ASTExtractor()
        code = "# Title\n\n## Subtitle\n"
        symbols, _ = extractor.extract(Path("README.md"), code)
        names = {s.name for s in symbols}

        assert "Title" in names
        assert "Subtitle" in names

    def test_extract_empty_file(self):
        extractor = ASTExtractor()
        symbols, refs = extractor.extract(Path("test.py"), "")

        assert symbols == []
        assert refs == []

    def test_extract_unsupported_language(self):
        extractor = ASTExtractor()
        symbols, refs = extractor.extract(Path("test.xyz"), "some random code")

        assert symbols == []
        assert refs == []


class TestExtractedSymbol:
    """Test ExtractedSymbol dataclass."""

    def test_creation(self):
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
