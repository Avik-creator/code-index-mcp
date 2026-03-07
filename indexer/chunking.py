"""Semantic chunking for code using AST boundaries."""

from pathlib import Path
from dataclasses import dataclass
from typing import Optional


@dataclass
class CodeChunk:
    """Represents a semantic code chunk."""

    text: str
    start_line: int
    end_line: int
    symbol_name: Optional[str]
    symbol_type: Optional[str]


class ChunkGenerator:
    """Generate semantic chunks from code based on AST boundaries."""

    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 300):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk_file(self, content: str, symbols: list) -> list[CodeChunk]:
        """Chunk file content based on symbols or fallback to lines."""
        if not content:
            return []

        if symbols:
            return self._chunk_by_symbols(content, symbols)
        return self._chunk_by_lines(content)

    def _chunk_by_symbols(self, content: str, symbols: list) -> list[CodeChunk]:
        """Chunk code by symbol boundaries."""
        chunks = []
        lines = content.split("\n")

        for symbol in symbols:
            start = symbol.start_line - 1
            end = symbol.end_line

            if start < 0 or end > len(lines):
                continue

            chunk_text = "\n".join(lines[start:end])

            if len(chunk_text) > self.chunk_size:
                chunks.extend(
                    self._split_large_chunk(
                        chunk_text, start + 1, end, symbol.name, symbol.symbol_type
                    )
                )
            else:
                chunks.append(
                    CodeChunk(
                        text=chunk_text,
                        start_line=start + 1,
                        end_line=end,
                        symbol_name=symbol.name,
                        symbol_type=symbol.symbol_type,
                    )
                )

        return chunks

    def _chunk_by_lines(self, content: str) -> list[CodeChunk]:
        """Fallback: chunk by lines with size limit."""
        chunks = []
        lines = content.split("\n")

        start_line = 1
        current_chunk = []

        for i, line in enumerate(lines):
            current_chunk.append(line)

            if len("\n".join(current_chunk)) >= self.chunk_size:
                chunk_text = "\n".join(current_chunk)
                chunks.append(
                    CodeChunk(
                        text=chunk_text,
                        start_line=start_line,
                        end_line=i + 1,
                        symbol_name=None,
                        symbol_type=None,
                    )
                )

                avg_chars_per_line = max(
                    1, len(chunk_text) // max(1, len(current_chunk))
                )
                overlap_line_count = max(0, self.chunk_overlap // avg_chars_per_line)
                overlap_line_count = min(
                    overlap_line_count, max(0, len(current_chunk) - 1)
                )
                overlap_lines = (
                    current_chunk[-overlap_line_count:]
                    if overlap_line_count > 0
                    else []
                )
                start_line = i - len(overlap_lines) + 2
                current_chunk = overlap_lines.copy()

        if current_chunk:
            chunks.append(
                CodeChunk(
                    text="\n".join(current_chunk),
                    start_line=start_line,
                    end_line=len(lines),
                    symbol_name=None,
                    symbol_type=None,
                )
            )

        return chunks

    def _split_large_chunk(
        self,
        text: str,
        start_line: int,
        end_line: int,
        symbol_name: str,
        symbol_type: str,
    ) -> list[CodeChunk]:
        """Split a large chunk into smaller pieces."""
        chunks = []
        lines = text.split("\n")

        if len(lines) <= 1:
            return [
                CodeChunk(
                    text=text,
                    start_line=start_line,
                    end_line=end_line,
                    symbol_name=symbol_name,
                    symbol_type=symbol_type,
                )
            ]

        chars_per_line = max(1, len(text) // max(1, len(lines)))
        lines_per_chunk = max(1, self.chunk_size // chars_per_line)
        overlap_lines = max(0, self.chunk_overlap // chars_per_line)
        overlap_lines = min(overlap_lines, max(0, lines_per_chunk - 1))

        current_start = 0
        while current_start < len(lines):
            current_end = min(current_start + lines_per_chunk, len(lines))

            chunk_lines = lines[current_start:current_end]
            chunk_text = "\n".join(chunk_lines)

            chunks.append(
                CodeChunk(
                    text=chunk_text,
                    start_line=start_line + current_start,
                    end_line=start_line + current_end - 1,
                    symbol_name=symbol_name,
                    symbol_type=symbol_type,
                )
            )

            if current_end >= len(lines):
                break

            # If overlap is larger than the produced chunk, avoid moving backwards.
            next_start = current_end - overlap_lines
            if next_start <= current_start:
                next_start = current_end

            current_start = next_start

        return chunks


def chunk_code(
    content: str,
    file_path: Path,
    symbols: list = None,
    chunk_size: int = 1000,
    chunk_overlap: int = 300,
) -> list[CodeChunk]:
    """Convenience function to chunk code."""
    generator = ChunkGenerator(chunk_size, chunk_overlap)
    return generator.chunk_file(content, symbols)
