# Code Indexer MCP Server

An MCP (Model Context Protocol) server for code indexing with **two parallel pipelines**: structural indexing (AST + symbol graph) and semantic indexing (embeddings).

## Architecture

```
                Git Repository
                       │
                       ▼
              File Loader + Filter
                       │
              ┌────────┴────────┐
              ▼                 ▼
        AST Pipeline       Semantic Pipeline
        (structure)        (meaning)
              │                 │
              ▼                 ▼
        Symbol Graph        Embeddings
              │                 │
              └──────────┬──────┘
                         ▼
                  Query Engine
                         │
                         ▼
                   MCP Server
```

## Features

- **Dual Pipeline Indexing**: AST-based structural indexing + semantic embeddings
- **Symbol Graph**: Track function calls, imports, inheritance
- **Incremental Updates**: File watching via Git for real-time updates
- **Semantic Search**: Natural language code search using embeddings
- **Reference Tracking**: Find all references to any symbol
- **Call Graph Analysis**: Understand code flow
- **Multi-language Support**: Python, JavaScript, TypeScript, Go, Rust, Java, C/C++, and more
- **Default Ignore Rules**: Skip vendor, cache, build, VCS, and lockfile artifacts such as `node_modules`, `.git`, `.next`, `.wrangler`, `dist`, and `package-lock.json`

## Installation

```bash
pip install -e .
```

## Configuration

The server can be configured via environment variables or `config.py`:

| Variable | Default | Description |
||
| `EM----------|---------|-------------BEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Embedding model |
| `CHUNK_SIZE` | `1000` | Chunk size for embeddings |
| `CHUNK_OVERLAP` | `300` | Overlap between chunks |

## Available Tools

### `index_repository`
Index a repository for code search.

```json
{
  "path": "/path/to/repo",
  "name": "my-repo",
  "watch": true
}
```

### `search_code`
Semantic search across indexed code.

```json
{
  "query": "how does authentication work",
  "repo_id": "optional-repo-id",
  "top_k": 10
}
```

### `find_symbol`
Find a symbol by name.

```json
{
  "name": "createUser",
  "repo_id": "optional-repo-id"
}
```

### `find_references`
Find all references to a symbol.

```json
{
  "symbol_id": 123
}
```

### `get_call_graph`
Get call graph for a function.

```json
{
  "symbol_id": 123,
  "depth": 3
}
```

### `get_dependencies`
Get file dependencies.

```json
{
  "file_path": "src/auth/login.ts",
  "repo_id": "repo-id"
}
```

### `list_repositories`
List all indexed repositories.

### `delete_repository`
Delete a repository and its index.

```json
{
  "repo_id": "repo-id"
}
```

### `get_file_context`
Get detailed file context including symbols and chunks.

```json
{
  "file_path": "src/auth/login.ts",
  "repo_id": "repo-id"
}
```

### `start_watching`
Start file watching for incremental indexing.

```json
{
  "repo_id": "repo-id"
}
```

### `stop_watching`
Stop file watching.

```json
{
  "repo_id": "repo-id"
}
```

## Usage with Claude Desktop

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "code-indexer": {
      "command": "python",
      "args": ["/path/to/code-indexer/main.py"]
    }
  }
}
```

## Usage with Claude Code

```bash
claude mcp add --scope user --transport stdio code-indexer python /path/to/code-indexer/main.py
```

## Development

Install dev dependencies:

```bash
pip install -e ".[dev]"
```

Run tests:

```bash
pytest
```

## Performance

| Repo Size | Initial Index |
|-----------|---------------|
| 10k files | ~30 sec |
| 50k files | ~2 min |
| 100k files | ~4 min |

Incremental update: <1 sec per file

## Project Structure

```
code-indexer/
├── config.py              # Configuration
├── main.py                # Entry point
├── storage/
│   ├── database.py        # SQLite metadata storage
│   └── vectorstore.py     # LanceDB vector storage
├── indexer/
│   ├── indexer.py         # Main indexer
│   ├── ast_extractor.py   # AST/symbol extraction
│   └── chunking.py        # Semantic chunking
├── watcher/
│   └── watcher.py         # Git-based file watching
└── mcp_server/
    └── server.py          # MCP server
```

## License

MIT
