from __future__ import annotations

import json
import os
import subprocess
import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path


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


def send_message(process: subprocess.Popen[str], message: dict) -> None:
    assert process.stdin is not None
    process.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
    process.stdin.flush()


def read_response(process: subprocess.Popen[str], expected_id: int) -> dict:
    assert process.stdout is not None
    while True:
        line = process.stdout.readline()
        if line == "":
            raise RuntimeError("GitHub MCP server exited before returning a response")

        data = json.loads(line)
        if data.get("id") == expected_id:
            return data


def parse_args() -> Namespace:
    parser = ArgumentParser(
        description="Start the GitHub MCP Docker image and test stdio JSON-RPC calls."
    )
    parser.add_argument("--owner", default="modelcontextprotocol")
    parser.add_argument("--repo", default="servers")
    parser.add_argument("--path", default="README.md")
    parser.add_argument("--branch", default=None)
    parser.add_argument("--search-query", default=None)
    parser.add_argument(
        "--tools-only",
        action="store_true",
        help="Only run initialize and tools/list.",
    )
    parser.add_argument(
        "--search-repositories",
        action="store_true",
        help="Call the GitHub MCP search_repositories tool.",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print a compact summary for tool responses.",
    )
    return parser.parse_args()


def print_response(response: dict, summary: bool = False) -> None:
    if not summary:
        print(json.dumps(response, indent=2, ensure_ascii=False))
        return

    content = response.get("result", {}).get("content", [])
    if not content:
        print(json.dumps(response, indent=2, ensure_ascii=False))
        return

    text = content[0].get("text", "")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        print(text)
        return

    items = payload.get("items")
    if isinstance(items, list):
        print(f"total_count={payload.get('total_count')}")
        for item in items:
            print(
                f"- {item.get('full_name')} | private={item.get('private')} | "
                f"default_branch={item.get('default_branch')} | {item.get('html_url')}"
            )
        return

    print(json.dumps(payload, indent=2, ensure_ascii=False))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    args = parse_args()
    env = os.environ.copy()
    env.update(load_env_file(ENV_FILE))

    command = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--env",
        "GITHUB_PERSONAL_ACCESS_TOKEN",
        IMAGE,
    ]

    process = subprocess.Popen(
        command,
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
                        "name": "self-mcp-server-local-test",
                        "version": "0.1.0",
                    },
                },
            },
        )
        initialize_response = read_response(process, 1)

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

        if not args.summary:
            print(json.dumps(initialize_response, indent=2, ensure_ascii=False))
            print(json.dumps(tools_response, indent=2, ensure_ascii=False))

        if args.search_repositories:
            send_message(
                process,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "search_repositories",
                        "arguments": {
                            "query": args.search_query or "user:modelcontextprotocol",
                            "page": 1,
                            "perPage": 10,
                        },
                    },
                },
            )
            search_response = read_response(process, 3)
            print_response(search_response, summary=args.summary)

        elif not args.tools_only:
            file_args = {
                "owner": args.owner,
                "repo": args.repo,
                "path": args.path,
            }
            if args.branch:
                file_args["branch"] = args.branch

            send_message(
                process,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "get_file_contents",
                        "arguments": file_args,
                    },
                },
            )
            file_response = read_response(process, 3)
            print_response(file_response, summary=args.summary)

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
