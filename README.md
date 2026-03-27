# Code Indexer MCP Server

MCP server for indexing and searching code with two pipelines:
- Structural pipeline: AST -> symbols/references/call graph
- Semantic pipeline: chunks -> embeddings -> vector search

## Architecture

```
Git Repository
  -> File Discovery + Filters
  -> AST Pipeline (structure) -> Symbol Graph (SQLite)
  -> Semantic Pipeline (meaning) -> Embeddings (Chroma)
  -> Query Engine
  -> MCP Server
```

## Key Behavior

- Hybrid search:
  - semantic search first
  - fallback to CLI text search (`rg` -> `ug` -> `grep`)
  - fallback to SQLite chunk keyword search
- Repository identifier support:
  - tools accept both hashed `repo_id` and repository `name`
- Watcher controls:
  - runtime status/config via MCP tools
- Default ignore rules skip generated/vendor/build/cache artifacts (`node_modules`, `.git`, `.next`, lockfiles, etc.)

## Installation

```bash
pip install -e .
```

## MCP Config (Recommended)

Use the command name `code-index-mcp`.

Published/installed package:

```json
{
  "mcpServers": {
    "code-index": {
      "command": "uvx",
      "args": ["code-index-mcp"]
    }
  }
}
```

Local repo (without publishing):

```json
{
  "mcpServers": {
    "code-index": {
      "command": "uvx",
      "args": ["--from", "/absolute/path/to/code-indexer", "code-index-mcp"]
    }
  }
}
```

## Available Tools

- `index_repository(path, name?)`
- `search_code(query, repo_id?, top_k?)`
- `find_symbol(name, repo_id?)`
- `find_references(symbol_id)`
- `get_call_graph(symbol_id, depth?)`
- `get_dependencies(file_path, repo_id?)`
- `get_file_context(file_path, repo_id?)`
- `list_repositories()`
- `delete_repository(repo_id)`
- `get_file_watcher_status()`
- `configure_file_watcher(enabled?, debounce_ms?)`

## Usage Notes

- For `repo_id`, you can pass:
  - actual hash ID (for example `3c434d2a8c50801a`)
  - repository name (for example `mcp-memory-cloudflare`)
- For text-heavy queries where semantic search misses, `search_code` now returns grep-style fallback matches.

## Troubleshooting

### Common Issues

1. **Configuration validation errors**
   - Problem: Invalid or missing configuration values
   - Solution: Ensure all paths exist and numeric values are positive. Check `included_patterns`/`excluded_patterns` are valid globs.

2. **Indexing failures**
   - Problem: Files not being indexed
   - Solution: Verify `max_file_size_bytes` isn't too small and `skip_binary_files` isn't blocking valid files

3. **Search returns no results**
   - Problem: Semantic search misses relevant matches
   - Solution: Try increasing `chunk_overlap` or adjusting `embedding_batch_size` for better context capture

4. **Watcher not updating**
   - Problem: File changes not detected
   - Solution: Check `watch_debounce_ms` isn't too high and file system events are properly triggered

5. **Dependency issues**
   - Problem: Missing tree-sitter languages
   - Solution: Ensure all required languages are pinned in `pyproject.toml` as per the registry design doc

## Development

```bash
pip install -e ".[dev]"
pytest
```

## License

MIT
