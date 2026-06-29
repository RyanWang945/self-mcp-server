"""FastMCP server factory."""

from __future__ import annotations

from akshare_mcp.tools import ALL_TOOLS as AKSHARE_TOOLS
from fred_mcp.tools import ALL_TOOLS as FRED_TOOLS


def create_server():
    from fastmcp import FastMCP

    mcp = FastMCP(name="Self MCP Server")
    for tool in [*FRED_TOOLS, *AKSHARE_TOOLS]:
        mcp.add_tool(tool)
    return mcp


mcp = create_server()


if __name__ == "__main__":
    mcp.run()
