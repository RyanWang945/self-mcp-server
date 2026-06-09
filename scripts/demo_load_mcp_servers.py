from __future__ import annotations

import json
import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_loader import StdioMcpClient, load_mcp_config


DEFAULT_CONFIG = ROOT / "deployments" / "mcp.local.yaml"


def parse_args() -> Namespace:
    parser = ArgumentParser(description="Load local FRED and GitHub MCP servers and call sample tools.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Path to the local MCP YAML config.")
    parser.add_argument("--tools-only", action="store_true", help="Only initialize servers and list tools.")
    parser.add_argument("--timeout", type=float, default=45.0, help="Per-request timeout in seconds.")
    return parser.parse_args()


def compact_tool_result(response: dict[str, Any]) -> str:
    content = response.get("result", {}).get("content", [])
    if not isinstance(content, list) or not content:
        return json.dumps(response, ensure_ascii=False)[:500]

    text_parts = [item.get("text") for item in content if isinstance(item, dict)]
    text = "\n".join(part for part in text_parts if isinstance(part, str))
    if not text:
        return json.dumps(response, ensure_ascii=False)[:500]

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text[:500]

    if isinstance(payload, dict) and payload.get("ok") is True:
        data = payload.get("data")
        if isinstance(data, list):
            return f"ok=true items={len(data)} first={_first_item_name(data)}"
        return f"ok=true data={json.dumps(data, ensure_ascii=False)[:300]}"

    if isinstance(payload, dict) and isinstance(payload.get("items"), list):
        items = payload["items"]
        return f"items={len(items)} total_count={payload.get('total_count')} first={_first_item_name(items)}"

    return json.dumps(payload, ensure_ascii=False)[:500]


def _first_item_name(items: list[Any]) -> str:
    first = items[0] if items else {}
    if not isinstance(first, dict):
        return ""
    return str(first.get("key") or first.get("full_name") or first.get("name") or first.get("series_id") or "")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    args = parse_args()
    servers = load_mcp_config(args.config)
    if not servers:
        raise SystemExit("No enabled MCP servers found.")

    clients: dict[str, StdioMcpClient] = {}
    try:
        print(f"config={Path(args.config).resolve()}")
        for name, server_config in servers.items():
            client = StdioMcpClient(server_config, timeout_seconds=args.timeout)
            clients[name] = client
            client.initialize()
            tools = client.list_tools()
            tool_names = [tool.get("name", "") for tool in tools]
            preview = ", ".join(str(tool_name) for tool_name in tool_names[:8])
            print(f"[{name}] loaded tools={len(tools)} preview={preview}")

        if args.tools_only:
            return 0

        if "fred" in clients:
            response = clients["fred"].call_tool(
                "fred_get_canonical_indicators",
                {"include_metadata": False},
            )
            print(f"[fred] call fred_get_canonical_indicators -> {compact_tool_result(response)}")

        if "github" in clients:
            response = clients["github"].call_tool(
                "search_repositories",
                {
                    "query": "repo:modelcontextprotocol/servers",
                    "page": 1,
                    "perPage": 1,
                },
            )
            print(f"[github] call search_repositories -> {compact_tool_result(response)}")

        return 0
    finally:
        for client in clients.values():
            client.close()


if __name__ == "__main__":
    raise SystemExit(main())
