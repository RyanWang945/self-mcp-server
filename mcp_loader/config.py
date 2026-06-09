"""Load local MCP server process definitions from YAML."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import dotenv_values

_ENV_REF_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


@dataclass(frozen=True, slots=True)
class McpServerConfig:
    name: str
    command: str
    args: list[str] = field(default_factory=list)
    type: str = "stdio"
    cwd: Path | None = None
    env_files: list[Path] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    required_env: list[str] = field(default_factory=list)
    enabled: bool = True

    def build_env(self, base_env: dict[str, str] | None = None) -> dict[str, str]:
        merged = dict(base_env or os.environ)

        for env_file in self.env_files:
            if not env_file.exists():
                continue
            for key, value in dotenv_values(env_file).items():
                if value is not None:
                    merged[key] = value

        for key, value in self.env.items():
            merged[key] = _expand_env_refs(str(value), merged)

        missing = [
            name
            for name in self.required_env
            if not merged.get(name) or merged[name].startswith("your_")
        ]
        if missing:
            names = ", ".join(missing)
            raise ValueError(f"MCP server '{self.name}' is missing required env: {names}")

        return merged


def load_mcp_config(path: str | Path) -> dict[str, McpServerConfig]:
    config_path = Path(path).resolve()
    root = config_path.parents[1] if config_path.parent.name == "deployments" else config_path.parent
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{config_path} must contain a YAML mapping")

    servers = raw.get("mcpServers") or raw.get("mcp_servers") or raw.get("mcp")
    if not isinstance(servers, dict):
        raise ValueError(f"{config_path} must define mcpServers")

    loaded: dict[str, McpServerConfig] = {}
    for name, item in servers.items():
        if not isinstance(name, str) or not isinstance(item, dict):
            raise ValueError("Each MCP server entry must be a mapping")
        server = _load_server(name=name, item=item, root=root)
        if server.enabled:
            loaded[name] = server

    return loaded


def _load_server(name: str, item: dict[str, Any], root: Path) -> McpServerConfig:
    command = item.get("command")
    args = item.get("args", [])

    # OpenCode-style local config often uses command as the whole argv list.
    if isinstance(command, list):
        if not command:
            raise ValueError(f"MCP server '{name}' command list cannot be empty")
        command, args = command[0], command[1:]

    if not isinstance(command, str) or not command:
        raise ValueError(f"MCP server '{name}' requires a command")
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        raise ValueError(f"MCP server '{name}' args must be a list of strings")

    env = item.get("env", item.get("environment", {}))
    if not isinstance(env, dict) or not all(isinstance(key, str) for key in env):
        raise ValueError(f"MCP server '{name}' env must be a mapping")

    env_files = item.get("env_files", item.get("envFiles", []))
    if isinstance(env_files, str):
        env_files = [env_files]
    if not isinstance(env_files, list) or not all(isinstance(path, str) for path in env_files):
        raise ValueError(f"MCP server '{name}' env_files must be a list of strings")

    required_env = item.get("required_env", item.get("requiredEnv", []))
    if isinstance(required_env, str):
        required_env = [required_env]
    if not isinstance(required_env, list) or not all(isinstance(key, str) for key in required_env):
        raise ValueError(f"MCP server '{name}' required_env must be a list of strings")

    cwd = item.get("cwd")
    if cwd is not None and not isinstance(cwd, str):
        raise ValueError(f"MCP server '{name}' cwd must be a string")

    server_type = str(item.get("type", "stdio"))
    if server_type not in {"stdio", "local"}:
        raise ValueError(f"MCP server '{name}' only supports local stdio servers")

    return McpServerConfig(
        name=name,
        command=command,
        args=args,
        type="stdio",
        cwd=_resolve_path(root, cwd) if cwd else root,
        env_files=[_resolve_path(root, path) for path in env_files],
        env={key: str(value) for key, value in env.items()},
        required_env=required_env,
        enabled=bool(item.get("enabled", True)),
    )


def _resolve_path(root: Path, value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return root / path


def _expand_env_refs(value: str, env: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        return env.get(match.group(1), "")

    return _ENV_REF_RE.sub(replace, value)
