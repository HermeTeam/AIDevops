from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.domain.models import (
    McpServer,
    McpServerTransport,
)


ROOT = Path(__file__).resolve().parents[3]


def get_catalog_root() -> Path:
    configured = os.environ.get("SMART_MCP_CATALOG_PATH", settings.mcp_catalog_path)
    configured_path = Path(configured)
    if configured_path.exists():
        return configured_path

    local_repo_path = ROOT / "allmcps"
    if local_repo_path.exists():
        return local_repo_path
    return configured_path


def _transport_from_string(raw: str) -> McpServerTransport:
    raw = raw.lower()
    if raw in ("remote-via-proxy", "remote_via_proxy"):
        return McpServerTransport.remote_via_proxy
    if raw in ("stdio", "http"):
        return McpServerTransport(raw)
    return McpServerTransport.stdio


def _extract_server_config(config: dict[str, Any] | None) -> tuple[str | None, list[str], dict[str, str], str | None, dict[str, str], str]:
    """Extract command/args/env/url/headers/server_key from an mcpServers dict entry."""
    if config is None:
        return None, [], {}, None, {}, ""
    mcp_servers = config.get("mcpServers", {})
    if not mcp_servers:
        return None, [], {}, None, {}, ""

    key = next(iter(mcp_servers))
    entry = mcp_servers[key]
    if not isinstance(entry, dict):
        return None, [], {}, None, {}, key

    command = entry.get("command")
    args = entry.get("args", [])
    env = entry.get("env", {})
    url = entry.get("url") or entry.get("httpUrl")
    headers = entry.get("headers", {})
    return command, args, env, url, headers, key


def load_catalog(provider: str | None = None) -> list[McpServer]:
    """Load MCP servers from allmcps/{provider}/servers.json."""
    servers: list[McpServer] = []
    catalog_root = get_catalog_root()

    providers = [provider] if provider else [
        d.name for d in catalog_root.iterdir()
        if d.is_dir() and not d.name.startswith(".") and (d / "servers.json").exists()
    ] if catalog_root.exists() else []

    for prov in providers:
        path = catalog_root / prov / "servers.json"
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue

        for entry in data.get("servers", []):
            transport_str = entry.get("transport", "stdio")
            transport = _transport_from_string(transport_str)

            command, args, env, url, headers, server_key = _extract_server_config(
                entry.get("config", {})
            )

            model = McpServer(
                provider=prov,
                catalog_id=entry["id"],
                name=entry.get("name", entry["id"]),
                owner=entry.get("owner", ""),
                status=entry.get("status", "unknown"),
                transport=transport,
                source=entry.get("source", ""),
                command=command,
                args=args,
                env=env,
                url=url,
                headers=headers,
                mcp_server_key=server_key,
            )
            servers.append(model)

    return servers


def load_aws_catalog() -> list[McpServer]:
    return load_catalog(provider="aws")
