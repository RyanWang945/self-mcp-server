"""Small local MCP stdio loader used by demo scripts."""

from __future__ import annotations

from mcp_loader.config import McpServerConfig, load_mcp_config
from mcp_loader.stdio_client import StdioMcpClient

__all__ = ["McpServerConfig", "StdioMcpClient", "load_mcp_config"]
