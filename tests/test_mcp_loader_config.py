from pathlib import Path

from mcp_loader import load_mcp_config


def test_load_local_mcp_config_shape():
    servers = load_mcp_config(Path("deployments/mcp.local.yaml"))

    assert set(servers) == {"fred", "github"}
    assert servers["fred"].command == ".venv/Scripts/python.exe"
    assert servers["fred"].args == ["main.py"]
    assert servers["fred"].required_env == ["FRED_API_KEY"]
    assert servers["github"].command == "docker"
    assert "docker.xuanyuan.run/mcp/github:latest" in servers["github"].args
    assert servers["github"].required_env == ["GITHUB_PERSONAL_ACCESS_TOKEN"]


def test_env_file_values_are_loaded_without_exposing_them(tmp_path):
    config_path = tmp_path / "mcp.yaml"
    config_path.write_text(
        """
mcpServers:
  demo:
    command: "python"
    env_files: [".env"]
    required_env: ["DEMO_TOKEN"]
""",
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text("DEMO_TOKEN=secret\n", encoding="utf-8")

    servers = load_mcp_config(config_path)
    env = servers["demo"].build_env(base_env={})

    assert env["DEMO_TOKEN"] == "secret"
