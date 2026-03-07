"""Language specifications for Tree-sitter-backed extraction."""

from dataclasses import dataclass
from functools import lru_cache
from importlib import import_module
from pathlib import Path
from typing import Optional

from tree_sitter import Language, Query


@dataclass(frozen=True)
class LanguageSpec:
    """Defines how to load and query a single language grammar."""

    name: str
    extensions: tuple[str, ...]
    module_name: str
    language_fn: str = "language"
    query_attr: Optional[str] = "TAGS_QUERY"
    query_file: Optional[str] = None

    @lru_cache(maxsize=None)
    def module(self):
        """Load the backing Python grammar module."""
        return import_module(self.module_name)

    @lru_cache(maxsize=None)
    def language(self) -> Language:
        """Load the Tree-sitter language handle."""
        module = self.module()
        language_fn = getattr(module, self.language_fn)
        return Language(language_fn())

    def is_available(self) -> bool:
        """Return whether the language module and handle can be loaded."""
        try:
            self.language()
        except Exception:
            return False
        return True

    def query_source(self) -> str:
        """Resolve query text from package metadata or a local query file."""
        if self.query_file:
            query_path = Path(__file__).with_name("queries") / self.query_file
            return query_path.read_text(encoding="utf-8")

        if self.query_attr:
            module = self.module()
            query_text = getattr(module, self.query_attr, None)
            if query_text:
                return query_text

        return ""

    @lru_cache(maxsize=None)
    def query(self) -> Optional[Query]:
        """Build a compiled Tree-sitter query for the language."""
        query_text = self.query_source()
        if not query_text.strip():
            return None
        return Query(self.language(), query_text)

