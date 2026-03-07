"""AST extraction for code symbols using Tree-sitter."""

from pathlib import Path
from typing import Optional
import tree_sitter_languages
from tree_sitter import Language, Parser, Node
from dataclasses import dataclass


LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".jsx": "javascript",
    ".tsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".c": "c",
    ".cpp": "cpp",
    ".h": "c",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".kt": "kotlin",
    ".scala": "scala",
    ".vue": "vue",
    ".svelte": "svelte",
}


@dataclass
class ExtractedSymbol:
    """Represents an extracted code symbol."""

    name: str
    symbol_type: str
    start_line: int
    end_line: int
    signature: str
    full_content: str
    children: list["ExtractedSymbol"]


@dataclass
class SymbolReference:
    """Represents a reference between symbols."""

    from_name: str
    to_name: str
    reference_type: str


class ASTExtractor:
    """Extract symbols and references from code using Tree-sitter."""

    def __init__(self):
        self._parsers: dict[str, Parser] = {}
        self._languages: dict[str, Language] = {}

    def _get_language(self, ext: str) -> Optional[Language]:
        """Get Tree-sitter language for extension."""
        lang_name = LANGUAGE_MAP.get(ext)
        if lang_name is None:
            return None

        if lang_name not in self._languages:
            try:
                self._languages[lang_name] = tree_sitter_languages.get_language(
                    lang_name
                )
            except Exception:
                return None
        return self._languages.get(lang_name)

    def _get_parser(self, ext: str) -> Optional[Parser]:
        """Get a parser for the extension."""
        if ext not in self._parsers:
            lang = self._get_language(ext)
            if lang is None:
                return None
            parser = Parser(Language(lang))
            self._parsers[ext] = parser
        return self._parsers.get(ext)

    def extract(
        self, file_path: Path, content: str
    ) -> tuple[list[ExtractedSymbol], list[SymbolReference]]:
        """Extract symbols and references from file content."""
        ext = file_path.suffix.lower()
        parser = self._get_parser(ext)

        if parser is None:
            return [], []

        try:
            tree = parser.parse(bytes(content, "utf8"))
            symbols = self._extract_symbols(tree.root_node, content)
            refs = self._extract_references(tree.root_node, content, symbols)
            return symbols, refs
        except Exception:
            return [], []

    def _extract_symbols(self, node: Node, content: str) -> list[ExtractedSymbol]:
        """Recursively extract symbols from AST nodes."""
        symbols = []

        symbol_info = self._get_symbol_info(node)
        if symbol_info:
            symbols.append(symbol_info)

        for child in node.children:
            symbols.extend(self._extract_symbols(child, content))

        return symbols

    def _get_symbol_info(self, node: Node) -> Optional[ExtractedSymbol]:
        """Extract symbol information from a node."""
        node_type = node.type

        type_mapping = {
            "function_definition": "function",
            "class_definition": "class",
            "method_definition": "method",
            "function_declaration": "function",
            "arrow_function": "function",
            "function_expression": "function",
            "interface_declaration": "interface",
            "struct_definition": "struct",
            "enum_definition": "enum",
            "module_definition": "module",
            "import_statement": "import",
            "export_statement": "export",
        }

        symbol_type = type_mapping.get(node_type)
        if symbol_type is None:
            return None

        name = self._get_node_name(node)
        if not name:
            return None

        start_line = node.start_point.row + 1
        end_line = node.end_point.row + 1

        signature = self._get_signature(node, content)
        full_content = self._get_node_text(node, content)

        return ExtractedSymbol(
            name=name,
            symbol_type=symbol_type,
            start_line=start_line,
            end_line=end_line,
            signature=signature,
            full_content=full_content,
            children=[],
        )

    def _get_node_name(self, node: Node) -> Optional[str]:
        """Get the name of a symbol node."""
        name_field = node.child_by_field_name("name")
        if name_field:
            return name_field.text.decode("utf8")

        for child in node.children:
            if child.type in ("identifier", "property_identifier", "string"):
                return child.text.decode("utf8")
        return None

    def _get_signature(self, node: Node, content: str) -> str:
        """Get the signature of a function/method."""
        if node.type in (
            "function_definition",
            "method_definition",
            "function_declaration",
        ):
            params = node.child_by_field_name("parameters")
            if params:
                return self._get_node_text(node, content).split("{")[0].strip()
        return self._get_node_text(node, content).split("\n")[0][:200]

    def _get_node_text(self, node: Node, content: str) -> str:
        """Get text content of a node."""
        lines = content.split("\n")
        if node.start_point.row >= len(lines) or node.end_point.row >= len(lines):
            return ""
        return "\n".join(lines[node.start_point.row : node.end_point.row + 1])

    def _extract_references(
        self, node: Node, content: str, symbols: list[ExtractedSymbol]
    ) -> list[SymbolReference]:
        """Extract references between symbols."""
        refs = []

        if node.type in ("call", "member_expression"):
            callee = node.child_by_field_name("function") or node.child_by_field_name(
                "object"
            )
            if callee:
                refs.append(
                    SymbolReference(
                        from_name="",
                        to_name=callee.text.decode("utf8"),
                        reference_type="call",
                    )
                )

        for child in node.children:
            refs.extend(self._extract_references(child, content, symbols))

        return refs


def detect_language(file_path: Path) -> Optional[str]:
    """Detect language from file extension."""
    return LANGUAGE_MAP.get(file_path.suffix.lower())
