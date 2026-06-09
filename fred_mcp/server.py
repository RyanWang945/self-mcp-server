"""FastMCP server factory."""

from __future__ import annotations

from fred_mcp.tools import ALL_TOOLS


def create_server():
    from fastmcp import FastMCP

    mcp = FastMCP(name="FRED MCP Server")
    for tool in ALL_TOOLS:
        mcp.add_tool(tool)
    return mcp


mcp = create_server()


if __name__ == "__main__":
    mcp.run()
