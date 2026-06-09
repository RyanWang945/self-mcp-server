"""Configuration loading for the FRED MCP server."""

from __future__ import annotations

import os
from dataclasses import dataclass

from fred_mcp.errors import FredConfigError


@dataclass(frozen=True, slots=True)
class FredConfig:
    api_key: str
    timeout_seconds: float = 10.0
    cache_ttl_seconds: int = 3600
    base_url: str = "https://api.stlouisfed.org/fred"


def load_dotenv_if_available() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv()


def get_config() -> FredConfig:
    load_dotenv_if_available()
    api_key = os.getenv("FRED_API_KEY")
    if not api_key:
        raise FredConfigError("FRED_API_KEY is required.")

    timeout_seconds = _float_env("FRED_TIMEOUT_SECONDS", 10.0)
    cache_ttl_seconds = _int_env("FRED_CACHE_TTL_SECONDS", 3600)
    base_url = os.getenv("FRED_BASE_URL", "https://api.stlouisfed.org/fred")

    return FredConfig(
        api_key=api_key,
        timeout_seconds=timeout_seconds,
        cache_ttl_seconds=cache_ttl_seconds,
        base_url=base_url.rstrip("/"),
    )


def _float_env(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        parsed = float(value)
    except ValueError as exc:
        raise FredConfigError(f"{name} must be a number.") from exc
    if parsed <= 0:
        raise FredConfigError(f"{name} must be positive.")
    return parsed


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise FredConfigError(f"{name} must be an integer.") from exc
    if parsed <= 0:
        raise FredConfigError(f"{name} must be positive.")
    return parsed
