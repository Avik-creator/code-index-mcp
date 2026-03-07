# Tree-sitter Registry Design

## Goal

Replace the brittle `tree_sitter_languages` bundle with an explicit, query-driven Tree-sitter parser registry for a curated high-value language set.

## Decisions

- Pin grammar packages explicitly in `pyproject.toml`.
- Introduce `LanguageSpec` and a central registry keyed by file extension.
- Prefer package-provided `TAGS_QUERY` where it is good enough.
- Add local `.scm` query files where packages do not ship usable tags queries.
- Keep `ASTExtractor` focused on parser/query orchestration instead of language-specific conditionals.

## Initial Curated Set

- Python
- JavaScript
- TypeScript / TSX
- Go
- Rust
- Java
- C
- C++
- C#
- Ruby
- PHP
- Kotlin
- Swift
- Scala
- Lua
- Bash
- SQL
- YAML
- JSON
- TOML
- Markdown

## Extension Mechanism

To add a language:

1. Add a pinned grammar dependency.
2. Register a `LanguageSpec`.
3. Reuse package `TAGS_QUERY` or add a local `.scm` query file.
4. Add at least one extraction test.

## Tradeoffs

- This increases dependency count, but removes parser compatibility ambiguity.
- Query-based extraction is materially more correct than regex fallback, but still language-query quality depends on grammar/query coverage.
- Reference extraction depth will vary by language until richer queries are added.
