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

## Development

```bash
pip install -e ".[dev]"
pytest
```

## Troubleshooting

### Common Issues

1. **Configuration Errors**: Make sure to validate your configuration values. Check the `config.py` file for any invalid or missing values.
2. **Database Connection Issues**: Ensure that the database path is correct and the database file exists. Check the `db_path` value in the `config.py` file.
3. **Vector Store Issues**: Verify that the vector store path is correct and the directory exists. Check the `vector_store_path` value in the `config.py` file.
4. **Indexing Errors**: Check the indexing logs for any errors. You can find the indexing logs in the `logs` directory.
5. **Search Query Errors**: Ensure that the search query is valid and properly formatted. Check the `search_code` function in the `mcp_server/services/search.py` file.

### Debugging

1. **Enable Debug Mode**: Set the `DEBUG` environment variable to `True` to enable debug mode.
2. **Check Logs**: Check the logs for any errors or warnings. You can find the logs in the `logs` directory.
3. **Use a Debugger**: Use a debugger like `pdb` to step through the code and identify any issues.

## License

MIT
