"""MCP server implementation with code indexing tools."""

import json
from pathlib import Path

from mcp.server import Server
from mcp.types import Tool, TextContent

from config import Config, get_config
from indexer.indexer import CodeIndexer


class MCPTools:
    """MCP tools for code indexing."""

    def __init__(self, config: Config):
        self.config = config
        self.indexer = CodeIndexer(config)

    def register_tools(self, server: Server):
        """Register all MCP tools."""
        server.list_tools()

        @server.list_tools()
        def list_tools() -> list[Tool]:
            return [
                Tool(
                    name="index_repository",
                    description="Index a repository for code search. Automatically watches for file changes and updates the index incrementally.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Path to the repository to index",
                            },
                            "name": {
                                "type": "string",
                                "description": "Optional name for the repository",
                            },
                        },
                        "required": ["path"],
                    },
                ),
                Tool(
                    name="search_code",
                    description="Search code using semantic embeddings. Best for natural language queries about code.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Natural language search query",
                            },
                            "repo_id": {
                                "type": "string",
                                "description": "Optional repository ID to search in",
                            },
                            "top_k": {
                                "type": "number",
                                "description": "Number of results to return (default: 10)",
                            },
                        },
                        "required": ["query"],
                    },
                ),
                Tool(
                    name="find_symbol",
                    description="Find a symbol (function, class, etc.) by name across indexed repositories.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "name": {
                                "type": "string",
                                "description": "Symbol name to search for",
                            },
                            "repo_id": {
                                "type": "string",
                                "description": "Optional repository ID to search in",
                            },
                        },
                        "required": ["name"],
                    },
                ),
                Tool(
                    name="find_references",
                    description="Find all references to a symbol (where it's called, used, or imported).",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "symbol_id": {
                                "type": "number",
                                "description": "Symbol ID to find references for",
                            }
                        },
                        "required": ["symbol_id"],
                    },
                ),
                Tool(
                    name="get_call_graph",
                    description="Get the call graph for a function showing what it calls and what calls it.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "symbol_id": {
                                "type": "number",
                                "description": "Symbol ID to get call graph for",
                            },
                            "depth": {
                                "type": "number",
                                "description": "Depth of call graph traversal (default: 3)",
                            },
                        },
                        "required": ["symbol_id"],
                    },
                ),
                Tool(
                    name="get_dependencies",
                    description="Get dependencies (imports) for a file.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "file_path": {
                                "type": "string",
                                "description": "Path to the file",
                            },
                            "repo_id": {
                                "type": "string",
                                "description": "Repository ID",
                            },
                        },
                        "required": ["file_path"],
                    },
                ),
                Tool(
                    name="list_repositories",
                    description="List all indexed repositories.",
                ),
                Tool(
                    name="delete_repository",
                    description="Delete a repository and all its indexed data.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "repo_id": {
                                "type": "string",
                                "description": "Repository ID to delete",
                            }
                        },
                        "required": ["repo_id"],
                    },
                ),
                Tool(
                    name="get_file_context",
                    description="Get detailed context about a file including its symbols and chunks.",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "file_path": {
                                "type": "string",
                                "description": "Path to the file",
                            },
                            "repo_id": {
                                "type": "string",
                                "description": "Repository ID",
                            },
                        },
                        "required": ["file_path"],
                    },
                ),
            ]

        @server.call_tool()
        async def call_tool(name: str, arguments: dict | None) -> list[TextContent]:
            return await self._handle_tool(name, arguments or {})

    async def _handle_tool(self, name: str, args: dict) -> list[TextContent]:
        """Handle tool calls."""
        try:
            if name == "index_repository":
                result = self._index_repository(args)
            elif name == "search_code":
                result = self._search_code(args)
            elif name == "find_symbol":
                result = self._find_symbol(args)
            elif name == "find_references":
                result = self._find_references(args)
            elif name == "get_call_graph":
                result = self._get_call_graph(args)
            elif name == "get_dependencies":
                result = self._get_dependencies(args)
            elif name == "list_repositories":
                result = self._list_repositories()
            elif name == "delete_repository":
                result = self._delete_repository(args)
            elif name == "get_file_context":
                result = self._get_file_context(args)
            else:
                result = {"error": f"Unknown tool: {name}"}

            return [TextContent(type="text", text=json.dumps(result, indent=2))]

        except Exception as e:
            return [
                TextContent(type="text", text=json.dumps({"error": str(e)}, indent=2))
            ]

    def _index_repository(self, args: dict) -> dict:
        """Index a repository."""
        path = Path(args["path"])
        if not path.exists():
            return {"error": f"Path does not exist: {path}"}

        name = args.get("name")
        stats = self.indexer.index_repo(path, name)
        return stats

    def _search_code(self, args: dict) -> dict:
        """Search code semantically."""
        query = args["query"]
        repo_id = args.get("repo_id")
        top_k = args.get("top_k", 10)

        results = self.indexer.search_semantic(query, repo_id, top_k)
        return {"query": query, "results": results}

    def _find_symbol(self, args: dict) -> dict:
        """Find symbols by name."""
        name = args["name"]
        repo_id = args.get("repo_id")

        symbols = self.indexer.find_symbol(name, repo_id)
        return {"name": name, "symbols": symbols}

    def _find_references(self, args: dict) -> dict:
        """Find references to a symbol."""
        symbol_id = args["symbol_id"]

        refs = self.indexer.get_references(symbol_id)
        return {"symbol_id": symbol_id, "references": refs}

    def _get_call_graph(self, args: dict) -> dict:
        """Get call graph for a symbol."""
        symbol_id = args["symbol_id"]
        depth = args.get("depth", 3)

        graph = self.indexer.get_call_graph(symbol_id, depth)
        return {"symbol_id": symbol_id, "depth": depth, "graph": graph}

    def _get_dependencies(self, args: dict) -> dict:
        """Get dependencies for a file."""
        file_path = args["file_path"]
        repo_id = args.get("repo_id")

        file_info = self.indexer.db.get_file(repo_id, file_path)
        if not file_info:
            return {"error": "File not found"}

        symbols = self.indexer.db.get_symbols_by_file(file_info["id"])
        imports = [s for s in symbols if s["symbol_type"] == "import"]

        return {"file": file_path, "dependencies": imports}

    def _list_repositories(self) -> dict:
        """List all repositories."""
        repos = self.indexer.list_repos()
        return {"repositories": repos}

    def _delete_repository(self, args: dict) -> dict:
        """Delete a repository."""
        repo_id = args["repo_id"]
        self.indexer.delete_repo(repo_id)
        return {"deleted": repo_id}

    def _get_file_context(self, args: dict) -> dict:
        """Get file context."""
        file_path = args["file_path"]
        repo_id = args.get("repo_id")

        file_info = self.indexer.db.get_file(repo_id, file_path)
        if not file_info:
            return {"error": "File not found"}

        symbols = self.indexer.db.get_symbols_by_file(file_info["id"])
        chunks = self.indexer.db.get_chunks_by_file(file_info["id"])

        return {
            "file": file_path,
            "language": file_info["language"],
            "symbols": symbols,
            "chunks": [
                {
                    "start": c["start_line"],
                    "end": c["end_line"],
                    "preview": c["chunk_text"][:100],
                }
                for c in chunks
            ],
        }


def create_server(config: Config = None) -> Server:
    """Create and configure the MCP server."""
    config = config or get_config()

    server = Server("code-indexer-mcp")
    tools = MCPTools(config)
    tools.register_tools(server)

    return server
