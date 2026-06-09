from __future__ import annotations

import json
import os
import subprocess
import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import quote_plus


ROOT = Path(__file__).resolve().parents[1]
IMAGE = "docker.xuanyuan.run/mcp/playwright:latest"
HOST_OUTPUT_DIR = ROOT / ".codex_tmp" / "playwright-mcp-output"
CONTAINER_OUTPUT_DIR = "/tmp/playwright-mcp-output"
SCREENSHOT_NAME = "google-search.png"
SEARCH_RESULT_SCRIPT = (
    "() => ({ title: document.title, url: location.href, "
    "text: document.body.innerText.slice(0, 1000) })"
)


def send_message(process: subprocess.Popen[str], message: dict[str, Any]) -> None:
    assert process.stdin is not None
    process.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
    process.stdin.flush()


def read_response(process: subprocess.Popen[str], expected_id: int) -> dict[str, Any]:
    assert process.stdout is not None
    while True:
        line = process.stdout.readline()
        if line == "":
            raise RuntimeError("Playwright MCP server exited before returning a response")

        data = json.loads(line)
        if data.get("id") == expected_id:
            return data


def parse_args(argv: Sequence[str] | None = None) -> Namespace:
    parser = ArgumentParser(
        description="Start the Playwright MCP Docker image and test stdio JSON-RPC calls."
    )
    parser.add_argument(
        "--query",
        default="model context protocol",
        help="Google search query to open in the browser.",
    )
    parser.add_argument(
        "--tools-only",
        action="store_true",
        help="Only run initialize and tools/list.",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print compact summaries instead of full JSON-RPC responses.",
    )
    return parser.parse_args(argv)


def response_text(response: dict[str, Any]) -> str:
    content = response.get("result", {}).get("content", [])
    if not content:
        return json.dumps(response, indent=2, ensure_ascii=False)

    parts = []
    for item in content:
        text = item.get("text")
        if isinstance(text, str):
            parts.append(text)
    return "\n".join(parts) or json.dumps(response, indent=2, ensure_ascii=False)


def print_tools_summary(response: dict[str, Any]) -> None:
    tools = response.get("result", {}).get("tools", [])
    print("\nAvailable Playwright MCP tools")
    print(f"tools_count={len(tools)}")
    for tool in tools:
        print(f"- {tool.get('name')}: {tool.get('description', '')}")
    print()


def print_tool_response(response: dict[str, Any], summary: bool = False) -> None:
    if not summary:
        print(json.dumps(response, indent=2, ensure_ascii=False))
        return

    text = response_text(response)
    print(text[:2000])
    if len(text) > 2000:
        print("... <truncated>")


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    args = parse_args(argv)
    image = os.environ.get("PLAYWRIGHT_MCP_IMAGE", IMAGE)
    HOST_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    command = [
        "docker",
        "run",
        "--rm",
        "-i",
        "-v",
        f"{HOST_OUTPUT_DIR}:{CONTAINER_OUTPUT_DIR}",
        "-w",
        CONTAINER_OUTPUT_DIR,
        image,
        "--headless",
        "--no-sandbox",
        "--output-dir",
        CONTAINER_OUTPUT_DIR,
    ]

    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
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
                        "name": "self-mcp-server-playwright-local-test",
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

        print_tools_summary(tools_response)

        if not args.summary:
            print("Initialize response")
            print(json.dumps(initialize_response, indent=2, ensure_ascii=False))

        if args.tools_only:
            return 0

        search_url = f"https://www.google.com/search?q={quote_plus(args.query)}"
        send_message(
            process,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "browser_navigate",
                    "arguments": {"url": search_url},
                },
            },
        )
        navigate_response = read_response(process, 3)
        print_tool_response(navigate_response, summary=args.summary)

        send_message(
            process,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "browser_evaluate",
                    "arguments": {"function": SEARCH_RESULT_SCRIPT},
                },
            },
        )
        evaluate_response = read_response(process, 4)
        print_tool_response(evaluate_response, summary=args.summary)

        send_message(
            process,
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "browser_take_screenshot",
                    "arguments": {
                        "type": "png",
                        "filename": SCREENSHOT_NAME,
                        "fullPage": True,
                    },
                },
            },
        )
        screenshot_response = read_response(process, 5)
        print_tool_response(screenshot_response, summary=args.summary)
        print(f"screenshot={HOST_OUTPUT_DIR / SCREENSHOT_NAME}")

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


def test_playwright_mcp_stdio_smoke() -> None:
    assert main(["--query", "fastmcp github", "--summary"]) == 0


if __name__ == "__main__":
    raise SystemExit(main())
