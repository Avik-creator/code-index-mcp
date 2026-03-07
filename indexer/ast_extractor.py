"""AST extraction for code symbols using explicit Tree-sitter grammars."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from tree_sitter import Parser, QueryCursor

from indexer.languages.registry import EXTENSION_TO_SPEC, get_language_spec
from indexer.languages.specs import LanguageSpec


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

    def _get_spec(self, ext: str) -> Optional[LanguageSpec]:
        """Get the language spec for a file extension."""
        return get_language_spec(ext)

    def _get_parser(self, ext: str) -> Optional[Parser]:
        """Get a parser for the extension."""
        spec = self._get_spec(ext)
        if spec is None or not spec.is_available():
            return None

        if ext not in self._parsers:
            parser = Parser()
            parser.language = spec.language()
            self._parsers[ext] = parser
        return self._parsers.get(ext)

    def extract(
        self, file_path: Path, content: str
    ) -> tuple[list[ExtractedSymbol], list[SymbolReference]]:
        """Extract symbols and references from file content."""
        spec = self._get_spec(file_path.suffix.lower())
        parser = self._get_parser(file_path.suffix.lower())

        if spec is None or parser is None:
            return [], []

        query = spec.query()
        if query is None:
            return [], []

        tree = parser.parse(content.encode("utf-8"))
        cursor = QueryCursor(query)

        symbols: list[ExtractedSymbol] = []
        refs: list[SymbolReference] = []
        seen_symbols: set[tuple[str, str, int, int]] = set()
        seen_refs: set[tuple[str, str]] = set()

        for _, captures in cursor.matches(tree.root_node):
            name_node = self._first_capture(captures, "name")
            if name_node is None:
                continue

            name = self._node_text(name_node, content).strip().strip("\"'")
            if not name:
                continue

            definition_capture = self._find_capture(captures, "definition.")
            if definition_capture:
                capture_name, nodes = definition_capture
                symbol_node = nodes[0]
                symbol_type = capture_name.split(".", 1)[1]
                key = (
                    name,
                    symbol_type,
                    symbol_node.start_point.row + 1,
                    symbol_node.end_point.row + 1,
                )
                if key not in seen_symbols:
                    seen_symbols.add(key)
                    full_content = self._node_text(symbol_node, content)
                    symbols.append(
                        ExtractedSymbol(
                            name=name,
                            symbol_type=symbol_type,
                            start_line=symbol_node.start_point.row + 1,
                            end_line=symbol_node.end_point.row + 1,
                            signature=full_content.splitlines()[0][:200]
                            if full_content
                            else "",
                            full_content=full_content,
                            children=[],
                        )
                    )

            reference_capture = self._find_capture(captures, "reference.")
            if reference_capture:
                capture_name, _ = reference_capture
                ref_type = capture_name.split(".", 1)[1]
                ref_key = (name, ref_type)
                if ref_key not in seen_refs:
                    seen_refs.add(ref_key)
                    refs.append(
                        SymbolReference(
                            from_name="",
                            to_name=name,
                            reference_type=ref_type,
                        )
                    )

        return symbols, refs

    def available_languages(self) -> dict[str, bool]:
        """Return availability for registered languages."""
        return {spec.name: spec.is_available() for spec in set(EXTENSION_TO_SPEC.values())}

    @staticmethod
    def _first_capture(captures: dict[str, list], capture_name: str):
        """Get the first node for a capture."""
        nodes = captures.get(capture_name)
        return nodes[0] if nodes else None

    @staticmethod
    def _find_capture(captures: dict[str, list], prefix: str):
        """Find the first capture matching a given prefix."""
        for capture_name, nodes in captures.items():
            if capture_name.startswith(prefix) and nodes:
                return capture_name, nodes
        return None

    @staticmethod
    def _node_text(node, content: str) -> str:
        """Extract node text from the original content."""
        return content[node.start_byte : node.end_byte]


def detect_language(file_path: Path) -> Optional[str]:
    """Detect language from file extension."""
    spec = get_language_spec(file_path.suffix.lower())
    return spec.name if spec else None
