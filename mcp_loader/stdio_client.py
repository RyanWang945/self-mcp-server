"""Line-delimited JSON-RPC client for local MCP stdio servers."""

from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from mcp_loader.config import McpServerConfig


class StdioMcpClient:
    def __init__(self, config: McpServerConfig, *, timeout_seconds: float = 30.0) -> None:
        self.config = config
        self.timeout_seconds = timeout_seconds
        self._process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._responses: queue.Queue[dict[str, Any]] = queue.Queue()
        self._request_id = 0

    @property
    def command_line(self) -> list[str]:
        return [self.config.command, *self.config.args]

    def start(self) -> None:
        if self._process is not None:
            return

        self._process = subprocess.Popen(
            self.command_line,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            cwd=str(self.config.cwd) if isinstance(self.config.cwd, Path) else None,
            env=self.config.build_env(),
        )
        self._reader = threading.Thread(target=self._read_stdout, daemon=True)
        self._reader.start()

    def initialize(self) -> dict[str, Any]:
        response = self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "self-mcp-server-demo-loader",
                    "version": "0.1.0",
                },
            },
        )
        self.notify("notifications/initialized", {})
        return response

    def list_tools(self) -> list[dict[str, Any]]:
        response = self.request("tools/list", {})
        tools = response.get("result", {}).get("tools", [])
        if not isinstance(tools, list):
            raise RuntimeError(f"MCP server '{self.config.name}' returned invalid tools/list payload")
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return self.request(
            "tools/call",
            {
                "name": name,
                "arguments": arguments or {},
            },
        )

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.start()
        self._request_id += 1
        request_id = self._request_id
        self._send(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": params or {},
            }
        )
        return self._read_response(request_id)

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        self.start()
        self._send(
            {
                "jsonrpc": "2.0",
                "method": method,
                "params": params or {},
            }
        )

    def close(self) -> None:
        process = self._process
        if process is None:
            return

        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        self._process = None

    def stderr_text(self) -> str:
        process = self._process
        if process is None or process.stderr is None:
            return ""
        try:
            return process.stderr.read()
        except ValueError:
            return ""

    def _send(self, payload: dict[str, Any]) -> None:
        process = self._process
        if process is None or process.stdin is None:
            raise RuntimeError(f"MCP server '{self.config.name}' is not running")
        if process.poll() is not None:
            raise RuntimeError(f"MCP server '{self.config.name}' exited with code {process.returncode}")

        process.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
        process.stdin.flush()

    def _read_response(self, request_id: int) -> dict[str, Any]:
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Timed out waiting for '{self.config.name}' response id={request_id}")

            process = self._process
            if process is not None and process.poll() is not None and self._responses.empty():
                stderr = self._stderr_after_exit()
                detail = f": {stderr}" if stderr else ""
                raise RuntimeError(
                    f"MCP server '{self.config.name}' exited with code {process.returncode}{detail}"
                )

            try:
                response = self._responses.get(timeout=min(remaining, 0.25))
            except queue.Empty:
                continue

            if response.get("id") != request_id:
                continue
            if "error" in response:
                raise RuntimeError(f"MCP server '{self.config.name}' returned error: {response['error']}")
            return response

    def _read_stdout(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            return

        for line in process.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(message, dict):
                self._responses.put(message)

    def _stderr_after_exit(self) -> str:
        process = self._process
        if process is None or process.stderr is None or process.poll() is None:
            return ""
        try:
            return process.stderr.read().strip()
        except ValueError:
            return ""

    def __enter__(self) -> StdioMcpClient:
        self.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
