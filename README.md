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
## Testing
### Installing Test Dependencies
To install the required test dependencies, run the following command:
```bash
pip install -e ".[dev]"
```
### Running the Full Test Suite
To run the full test suite, use the following command:
```bash
pytest
```
### Running a Single Test File
To run a single test file, use the following command:
```bash
pytest path/to/test_file.py
```
### Checking Test Coverage
To check the test coverage, use the following command:
```bash
pytest --cov
```
### Test Directory Structure
The test directory structure is as follows:
```
tests/
|-- test_file1.py
|-- test_file2.py
|-- ...
|-- conftest.py
```
## License
MIT