"""File processing utilities for the indexer."""

from pathlib import Path


class FileProcessor:
    """Handles file filtering and processing logic."""

    def __init__(self, config):
        self.config = config

    def get_files_to_index(self, repo_path: Path):
        """Get all files to index from a repository."""
        seen: set[Path] = set()
        for file_path in repo_path.rglob("*"):
            if not file_path.is_file():
                continue
            if self.should_exclude(file_path):
                continue
            if not self.should_include(file_path):
                continue
            if file_path in seen:
                continue
            seen.add(file_path)
            yield file_path

    def should_include(self, file_path: Path) -> bool:
        """Check if a file matches configured include patterns."""
        if not self.config.included_patterns:
            return True

        return any(
            file_path.match(pattern) for pattern in self.config.included_patterns
        )

    def should_exclude(self, file_path: Path) -> bool:
        """Check if a file should be excluded."""
        parts = file_path.parts

        for excluded in self.config.excluded_patterns:
            if excluded.startswith("."):
                for part in parts:
                    if part.startswith(excluded):
                        return True
            elif excluded in parts:
                return True

        return False

    def should_skip_file(self, file_path: Path) -> bool:
        """Skip binary, oversized, or generated files before indexing."""
        if (
            self.config.max_file_size_bytes
            and file_path.stat().st_size > self.config.max_file_size_bytes
        ):
            return True
        if self.config.skip_generated_files and self._looks_generated(file_path):
            return True
        if self.config.skip_binary_files and self.is_binary_file(file_path):
            return True
        return False

    def is_binary_file(self, file_path: Path) -> bool:
        """Check whether a file looks binary."""
        try:
            with file_path.open("rb") as handle:
                return b"\0" in handle.read(1024)
        except OSError:
            return True

    def _looks_generated(self, file_path: Path) -> bool:
        """Best-effort generated file detection."""
        name = file_path.name.lower()
        if name.endswith(".min.js") or name.endswith(".min.css"):
            return True
        if "generated" in name or "autogen" in name:
            return True
        try:
            header = file_path.read_text(encoding="utf-8", errors="ignore")[
                :512
            ].lower()
        except OSError:
            return True
        return "@generated" in header or "do not edit" in header
