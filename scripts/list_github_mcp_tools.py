from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "deployments" / "github-mcp" / ".env"
IMAGE = "docker.xuanyuan.run/mcp/github:latest"


def load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def send_message(process: subprocess.Popen[str], message: dict[str, Any]) -> None:
    assert process.stdin is not None
    process.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
    process.stdin.flush()


def read_response(process: subprocess.Popen[str], expected_id: int) -> dict[str, Any]:
    assert process.stdout is not None
    while True:
        line = process.stdout.readline()
        if line == "":
            raise RuntimeError("GitHub MCP server exited before returning a response")

        data = json.loads(line)
        if data.get("id") == expected_id:
            return data


def type_name(schema: dict[str, Any]) -> str:
    if "type" in schema:
        return str(schema["type"])
    if "anyOf" in schema:
        return " | ".join(type_name(item) for item in schema["anyOf"])
    return "unknown"


def print_tool(tool: dict[str, Any]) -> None:
    schema = tool.get("inputSchema", {})
    properties = schema.get("properties", {})
    required = set(schema.get("required", []))

    print(f"\n{tool.get('name')}")
    print(f"  description: {tool.get('description', '')}")

    if not properties:
        print("  params: none")
        return

    print("  params:")
    for name, prop_schema in properties.items():
        marker = "required" if name in required else "optional"
        description = prop_schema.get("description", "")
        suffix = f" - {description}" if description else ""
        print(f"    - {name}: {type_name(prop_schema)} ({marker}){suffix}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    env = os.environ.copy()
    env.update(load_env_file(ENV_FILE))

    process = subprocess.Popen(
        [
            "docker",
            "run",
            "--rm",
            "-i",
            "--env",
            "GITHUB_PERSONAL_ACCESS_TOKEN",
            IMAGE,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )

    try:
        send_message(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "self-mcp-server-tool-list-test",
                        "version": "0.1.0",
                    },
                },
            },
        )
        read_response(process, 1)

        send_message(
            process,
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            },
        )

        send_message(
            process,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list",
                "params": {},
            },
        )
        tools_response = read_response(process, 2)

        tools = tools_response.get("result", {}).get("tools", [])
        print(f"tools_count={len(tools)}")
        for tool in tools:
            print_tool(tool)

        return 0
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()

        stderr = process.stderr.read() if process.stderr is not None else ""
        if stderr:
            print(stderr, file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())

