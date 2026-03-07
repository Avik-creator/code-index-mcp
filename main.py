"""Main entry point for the Code Indexer MCP server."""

from mcp_server.server import mcp


def main() -> None:
    """Run MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
