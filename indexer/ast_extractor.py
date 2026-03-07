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


_TYPESCRIPT_NODE_TYPES = {
    "class_declaration",
    "abstract_class_declaration",
    "interface_declaration",
    "type_alias_declaration",
    "enum_declaration",
    "function_declaration",
    "method_definition",
    "lexical_declaration",
    "variable_declarator",
    "call_expression",
    "new_expression",
    "import_statement",
}


def _extract_js_symbols(
    node,
    content: str,
    definitions: list,
    refs: list,
    parent_type: str = "",
    depth: int = 0,
) -> None:
    """Recursively extract JavaScript symbols using direct node traversal."""
    if depth > 50:
        return

    node_type = node.type

    if node_type == "function_declaration":
        name_node = node.child_by_field_name("name")
        if name_node:
            name = name_node.text.decode("utf-8")
            definitions.append(
                (
                    name,
                    "function",
                    node.start_point.row + 1,
                    node.end_point.row + 1,
                    node.start_point.column,
                    node.end_point.column,
                    node.text.decode("utf-8"),
                )
            )

    elif node_type == "class_declaration":
        name_node = node.child_by_field_name("name")
        if name_node:
            name = name_node.text.decode("utf-8")
            definitions.append(
                (
                    name,
                    "class",
                    node.start_point.row + 1,
                    node.end_point.row + 1,
                    node.start_point.column,
                    node.end_point.column,
                    node.text.decode("utf-8"),
                )
            )

    elif node_type == "method_definition":
        name_node = node.child_by_field_name("name")
        if name_node:
            name = name_node.text.decode("utf-8")
            definitions.append(
                (
                    name,
                    "method",
                    node.start_point.row + 1,
                    node.end_point.row + 1,
                    node.start_point.column,
                    node.end_point.column,
                    node.text.decode("utf-8"),
                )
            )

    elif node_type == "lexical_declaration":
        for child in node.children:
            if child.type == "variable_declarator":
                name_node = child.child_by_field_name("name")
                value_node = child.child_by_field_name("value")
                if name_node and name_node.type == "identifier":
                    name = name_node.text.decode("utf-8")
                    if value_node:
                        value_type = value_node.type
                        symbol_type = (
                            "function"
                            if value_type in ("arrow_function", "function_expression")
                            else "variable"
                        )
                        definitions.append(
                            (
                                name,
                                symbol_type,
                                node.start_point.row + 1,
                                node.end_point.row + 1,
                                node.start_point.column,
                                node.end_point.column,
                                node.text.decode("utf-8"),
                            )
                        )

    elif node_type == "call_expression":
        func_node = node.child_by_field_name("function")
        if func_node:
            if func_node.type == "identifier":
                called = func_node.text.decode("utf-8")
                refs.append(("?", called, "call"))
            elif func_node.type == "member_expression":
                prop_node = func_node.child_by_field_name("property")
                if prop_node:
                    called = prop_node.text.decode("utf-8")
                    refs.append(("?", called, "call"))

    for child in node.children:
        _extract_js_symbols(child, content, definitions, refs, node_type, depth + 1)


def _extract_ts_symbols(
    node,
    content: str,
    definitions: list,
    refs: list,
    parent_type: str = "",
    depth: int = 0,
) -> None:
    """Recursively extract TypeScript symbols using direct node traversal."""
    if depth > 50:
        return

    node_type = node.type
    content_bytes = content.encode("utf-8")

    if node_type == "function_declaration":
        name_node = node.child_by_field_name("name")
        if name_node:
            name = name_node.text.decode("utf-8")
            definitions.append(
                (
                    name,
                    "function",
                    node.start_point.row + 1,
                    node.end_point.row + 1,
                    node.start_point.column,
                    node.end_point.column,
                    node.text.decode("utf-8"),
                )
            )

    elif node_type == "class_declaration":
        name_node = node.child_by_field_name("name")
        if name_node:
            name = name_node.text.decode("utf-8")
            definitions.append(
                (
                    name,
                    "class",
                    node.start_point.row + 1,
                    node.end_point.row + 1,
                    node.start_point.column,
                    node.end_point.column,
                    node.text.decode("utf-8"),
                )
            )

    elif node_type == "interface_declaration":
        name_node = node.child_by_field_name("name")
        if name_node:
            name = name_node.text.decode("utf-8")
            definitions.append(
                (
                    name,
                    "interface",
                    node.start_point.row + 1,
                    node.end_point.row + 1,
                    node.start_point.column,
                    node.end_point.column,
                    node.text.decode("utf-8"),
                )
            )

    elif node_type == "method_definition":
        name_node = node.child_by_field_name("name")
        if name_node:
            name = name_node.text.decode("utf-8")
            definitions.append(
                (
                    name,
                    "method",
                    node.start_point.row + 1,
                    node.end_point.row + 1,
                    node.start_point.column,
                    node.end_point.column,
                    node.text.decode("utf-8"),
                )
            )

    elif node_type == "lexical_declaration":
        for child in node.children:
            if child.type == "variable_declarator":
                name_node = child.child_by_field_name("name")
                value_node = child.child_by_field_name("value")
                if name_node and name_node.type == "identifier":
                    name = name_node.text.decode("utf-8")
                    if value_node:
                        value_type = value_node.type
                        symbol_type = (
                            "function"
                            if value_type in ("arrow_function", "function_expression")
                            else "variable"
                        )
                        definitions.append(
                            (
                                name,
                                symbol_type,
                                node.start_point.row + 1,
                                node.end_point.row + 1,
                                node.start_point.column,
                                node.end_point.column,
                                node.text.decode("utf-8"),
                            )
                        )

    elif node_type == "call_expression":
        func_node = node.child_by_field_name("function")
        if func_node:
            if func_node.type == "identifier":
                called = func_node.text.decode("utf-8")
                refs.append(("?", called, "call"))
            elif func_node.type == "member_expression":
                prop_node = func_node.child_by_field_name("property")
                if prop_node:
                    called = prop_node.text.decode("utf-8")
                    refs.append(("?", called, "call"))

    for child in node.children:
        _extract_ts_symbols(child, content, definitions, refs, node_type, depth + 1)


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
        ext = file_path.suffix.lower()

        if ext == ".ts" or ext == ".tsx":
            return self._extract_typescript(file_path, content)

        if ext in (".js", ".jsx", ".mjs", ".cjs"):
            return self._extract_javascript(file_path, content)

        spec = self._get_spec(ext)
        parser = self._get_parser(ext)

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
        seen_refs: set[tuple[str, str, str, int, int]] = set()

        definition_ranges: list[tuple[str, int, int, int, int]] = []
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
                    start_row = symbol_node.start_point.row
                    end_row = symbol_node.end_point.row
                    start_col = symbol_node.start_point.column
                    end_col = symbol_node.end_point.column
                    definition_ranges.append(
                        (name, start_row, end_row, start_col, end_col)
                    )
                    symbols.append(
                        ExtractedSymbol(
                            name=name,
                            symbol_type=symbol_type,
                            start_line=start_row + 1,
                            end_line=end_row + 1,
                            signature=full_content.splitlines()[0][:200]
                            if full_content
                            else "",
                            full_content=full_content,
                            children=[],
                        )
                    )

        for _, captures in cursor.matches(tree.root_node):
            name_node = self._first_capture(captures, "name")
            if name_node is None:
                continue
            to_name = self._node_text(name_node, content).strip().strip("\"'")
            if not to_name:
                continue

            reference_capture = self._find_capture(captures, "reference.")
            if reference_capture:
                capture_name, nodes = reference_capture
                ref_node = nodes[0]
                ref_type = capture_name.split(".", 1)[1]
                from_name = self._find_enclosing_symbol_name(
                    ref_node, definition_ranges
                )
                if not from_name:
                    continue
                ref_key = (
                    from_name,
                    to_name,
                    ref_type,
                    ref_node.start_point.row,
                    ref_node.start_point.column,
                )
                if ref_key not in seen_refs:
                    seen_refs.add(ref_key)
                    refs.append(
                        SymbolReference(
                            from_name=from_name,
                            to_name=to_name,
                            reference_type=ref_type,
                        )
                    )

        return symbols, refs

    def _extract_typescript(
        self, file_path: Path, content: str
    ) -> tuple[list[ExtractedSymbol], list[SymbolReference]]:
        """Extract symbols from TypeScript files using direct node traversal."""
        ext = file_path.suffix.lower()
        spec = self._get_spec(ext)
        if spec is None:
            return [], []

        parser = self._get_parser(ext)
        if parser is None:
            return [], []

        tree = parser.parse(content.encode("utf-8"))

        definitions: list = []
        refs: list = []

        _extract_ts_symbols(tree.root_node, content, definitions, refs)

        symbols = []
        seen = set()
        for (
            name,
            sym_type,
            start_line,
            end_line,
            start_col,
            end_col,
            full_content,
        ) in definitions:
            key = (name, sym_type, start_line, end_line)
            if key in seen:
                continue
            seen.add(key)

            lines = full_content.split("\n")
            signature = lines[0][:200] if lines else ""

            symbols.append(
                ExtractedSymbol(
                    name=name,
                    symbol_type=sym_type,
                    start_line=start_line,
                    end_line=end_line,
                    signature=signature,
                    full_content=full_content,
                    children=[],
                )
            )

        symbol_refs = []
        for from_name, to_name, ref_type in refs:
            symbol_refs.append(
                SymbolReference(
                    from_name=from_name, to_name=to_name, reference_type=ref_type
                )
            )

        return symbols, symbol_refs

    def _extract_javascript(
        self, file_path: Path, content: str
    ) -> tuple[list[ExtractedSymbol], list[SymbolReference]]:
        """Extract symbols from JavaScript files using direct node traversal."""
        ext = file_path.suffix.lower()
        spec = self._get_spec(ext)
        if spec is None:
            return [], []

        parser = self._get_parser(ext)
        if parser is None:
            return [], []

        tree = parser.parse(content.encode("utf-8"))

        definitions: list = []
        refs: list = []

        _extract_js_symbols(tree.root_node, content, definitions, refs)

        symbols = []
        seen = set()
        for (
            name,
            sym_type,
            start_line,
            end_line,
            start_col,
            end_col,
            full_content,
        ) in definitions:
            key = (name, sym_type, start_line, end_line)
            if key in seen:
                continue
            seen.add(key)

            lines = full_content.split("\n")
            signature = lines[0][:200] if lines else ""

            symbols.append(
                ExtractedSymbol(
                    name=name,
                    symbol_type=sym_type,
                    start_line=start_line,
                    end_line=end_line,
                    signature=signature,
                    full_content=full_content,
                    children=[],
                )
            )

        symbol_refs = []
        for from_name, to_name, ref_type in refs:
            symbol_refs.append(
                SymbolReference(
                    from_name=from_name, to_name=to_name, reference_type=ref_type
                )
            )

        return symbols, symbol_refs

    @staticmethod
    def _find_enclosing_symbol_name(
        ref_node, definition_ranges: list[tuple[str, int, int, int, int]]
    ) -> str:
        """Find the innermost enclosing symbol name for a reference node."""
        ref_row = ref_node.start_point.row
        ref_col = ref_node.start_point.column
        candidate: tuple[str, int, int, int, int] | None = None

        for item in definition_ranges:
            name, start_row, end_row, start_col, end_col = item
            starts_before = (ref_row > start_row) or (
                ref_row == start_row and ref_col >= start_col
            )
            ends_after = (ref_row < end_row) or (
                ref_row == end_row and ref_col <= end_col
            )
            if not (starts_before and ends_after):
                continue
            if candidate is None:
                candidate = item
                continue

            _, c_start_row, c_end_row, c_start_col, c_end_col = candidate
            candidate_span = (c_end_row - c_start_row, c_end_col - c_start_col)
            current_span = (end_row - start_row, end_col - start_col)
            if current_span < candidate_span:
                candidate = item

        return candidate[0] if candidate else ""

    def available_languages(self) -> dict[str, bool]:
        """Return availability for registered languages."""
        return {
            spec.name: spec.is_available() for spec in set(EXTENSION_TO_SPEC.values())
        }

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
        """Extract node text from the original content.

        Uses node.text.decode() to handle files with multi-byte characters
        (emojis, etc.) correctly, as tree-sitter uses byte offsets.
        """
        return node.text.decode("utf-8")


def detect_language(file_path: Path) -> Optional[str]:
    """Detect language from file extension."""
    spec = get_language_spec(file_path.suffix.lower())
    return spec.name if spec else None
