"""FRED FastMCP server package."""

from __future__ import annotations


def create_server():
    from fred_mcp.server import create_server as _create_server

    return _create_server()


__all__ = ["create_server"]
