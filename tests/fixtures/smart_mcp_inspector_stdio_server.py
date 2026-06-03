from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from smart_mcp_control_plane.domain.models import Tool, McpServerConnectionState  # noqa: E402
from smart_mcp_control_plane.services.bootstrap import build_app_state  # noqa: E402
from smart_mcp_control_plane.services.errors import ServiceError  # noqa: E402


PROTOCOL_VERSION = "2025-06-18"
PLAN_PROMPT = "Plan a FastAPI, Postgres, Redis, and S3 uploads SaaS on AWS under $300/month."
SESSION_ID = "inspector-cli-session"


class SmartMcpInspectorHarness:
    """Stdio MCP adapter serving tools from SmartMCP control plane + known catalog servers."""

    def __init__(self) -> None:
        self.app_state = build_app_state()
        self.capsule, self.artifact = self.app_state.service.plan(prompt=PLAN_PROMPT, session_id=SESSION_ID)
        self._auto_connect_http_servers()

    def _auto_connect_http_servers(self) -> None:
        for server in self.app_state.service.store.mcp_servers.values():
            if server.transport.value != "http":
                continue
            if server.connection_state != McpServerConnectionState.disconnected:
                continue
            self.app_state.service.server_manager.connect(server)
            self.app_state.service.store.mcp_servers[server.catalog_id] = server
            if server.connection_state == McpServerConnectionState.connected:
                discovered = self.app_state.service.server_manager.discover_tools(server)
                for tool in discovered:
                    self.app_state.service.store.tool_registry[tool.id] = tool

    def _all_tools(self) -> list[Tool]:
        return sorted(self.app_state.service.store.tool_registry.values(), key=lambda t: t.name)

    def _connected_server_tools(self) -> list[Tool]:
        result: list[Tool] = []
        for server in self.app_state.service.store.mcp_servers.values():
            if server.connection_state == McpServerConnectionState.connected:
                for tid in server.discovered_tool_ids:
                    tool = self.app_state.service.store.tool_registry.get(tid)
                    if tool:
                        result.append(tool)
        return result

    def _connect_server(self, catalog_id: str) -> dict[str, Any]:
        server = self.app_state.service.store.mcp_servers.get(catalog_id)
        if server is None:
            return {"ok": False, "error": f"Server '{catalog_id}' not found in catalog."}
        self.app_state.service.server_manager.connect(server)
        self.app_state.service.store.mcp_servers[server.catalog_id] = server
        if server.connection_state == McpServerConnectionState.connected:
            discovered = self.app_state.service.server_manager.discover_tools(server)
            for tool in discovered:
                self.app_state.service.store.tool_registry[tool.id] = tool
            return {
                "ok": True,
                "name": server.name,
                "state": server.connection_state.value,
                "tools_discovered": len(discovered),
                "tool_ids": [t.id for t in discovered],
            }
        return {
            "ok": False,
            "name": server.name,
            "state": server.connection_state.value,
            "error": server.connection_error or "unknown",
        }

    def _list_servers(self) -> list[dict[str, Any]]:
        return [
            {
                "catalog_id": s.catalog_id,
                "name": s.name,
                "transport": s.transport.value,
                "state": s.connection_state.value,
                "tools": len(s.discovered_tool_ids),
                "command": s.command,
                "url": s.url,
            }
            for s in sorted(self.app_state.service.store.mcp_servers.values(), key=lambda s: s.catalog_id)
        ]

    def initialize(self) -> dict[str, Any]:
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {},
                "prompts": {},
            },
            "serverInfo": {"name": "smart-mcp-inspector-test-harness", "version": "0.1.0"},
        }

    def list_tools(self) -> dict[str, Any]:
        tools = self._all_tools()
        return {"tools": [self._to_mcp_tool(tool) for tool in tools]}

    def call_tool(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}

        if name == "mcp.connect_server":
            catalog_id = arguments.get("catalog_id")
            if not isinstance(catalog_id, str):
                return self._tool_error("invalid_tool_arguments", "catalog_id is required.")
            result = self._connect_server(catalog_id)
            return {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, sort_keys=True)}],
                "structuredContent": result,
                "isError": not result["ok"],
            }

        if name == "mcp.list_servers":
            servers = self._list_servers()
            return {
                "content": [{"type": "text", "text": json.dumps(servers, ensure_ascii=False, indent=2)}],
                "structuredContent": {"servers": servers},
                "isError": False,
            }

        if name == "mcp.list_connected_tools":
            tools = [self._to_mcp_tool(t) for t in self._connected_server_tools()]
            return {
                "content": [{"type": "text", "text": json.dumps({"count": len(tools)}, ensure_ascii=False)}],
                "structuredContent": {"tools": tools},
                "isError": False,
            }

        if not isinstance(name, str):
            return self._tool_error("invalid_tool_arguments", "Tool name must be a string.")
        if not isinstance(arguments, dict):
            return self._tool_error("invalid_tool_arguments", "Tool arguments must be an object.")

        if name in {"mcp.connect_server", "mcp.list_servers", "mcp.list_connected_tools"}:
            return self._tool_error("tool_not_in_capsule", f"'{name}' is handled directly, not via capsule.")

        try:
            output = self.app_state.service.call_tool(
                capsule_id=self.capsule.id,
                tool_name=name,
                arguments=arguments,
            )
        except ServiceError as exc:

            if exc.reason_code == "tool_not_in_capsule":
                tool = self.app_state.service.store.tool_registry.get(name)
                if tool is not None:
                    server = self._find_server_for_tool(tool.id)
                    if server is not None:
                        try:
                            result = self._call_external_tool(server, tool, arguments)
                            return result
                        except ServiceError as ext_exc:
                            return self._tool_error(ext_exc.reason_code, ext_exc.message)

            return self._tool_error(exc.reason_code, exc.message)

        payload = output.model_dump(mode="json")
        return {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, sort_keys=True)}],
            "structuredContent": payload,
            "isError": False,
        }

    def _find_server_for_tool(self, tool_id: str):
        for server in self.app_state.service.store.mcp_servers.values():
            if tool_id in server.discovered_tool_ids:
                return server
        return None

    def _call_external_tool(self, server, tool, arguments: dict[str, Any]) -> dict[str, Any]:
        from smart_mcp_control_plane.domain.models import PolicyDecisionType
        output = self.app_state.service.server_manager.call_tool(
            server, tool.name, arguments, self.capsule
        )
        payload = output.model_dump(mode="json")
        return {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, sort_keys=True)}],
            "structuredContent": payload,
            "isError": output.status == "error",
        }

    @staticmethod
    def _to_mcp_tool(tool: Tool) -> dict[str, Any]:
        input_schema = tool.input_schema or {"type": "object", "properties": {}, "additionalProperties": True}
        if input_schema.get("type") != "object":
            input_schema = {"type": "object", "properties": {}, "additionalProperties": True}
        return {
            "name": tool.name,
            "description": tool.description,
            "inputSchema": input_schema,
            "annotations": {
                "title": tool.name,
                "readOnlyHint": tool.mutability == "read",
                "destructiveHint": tool.mutability == "mutate",
                "idempotentHint": True,
                "openWorldHint": tool.provider == "aws",
            },
        }

    @staticmethod
    def _tool_error(reason_code: str, message: str) -> dict[str, Any]:
        payload = {"reasonCode": reason_code, "message": message}
        return {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, sort_keys=True)}],
            "structuredContent": payload,
            "isError": True,
        }


def _jsonrpc_result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _jsonrpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _write(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def main() -> int:
    harness = SmartMcpInspectorHarness()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            _write(_jsonrpc_error(None, -32700, f"Parse error: {exc}"))
            continue

        request_id = request.get("id")
        method = request.get("method")
        params = request.get("params") or {}

        if request_id is None:
            continue

        try:
            if method == "initialize":
                result = harness.initialize()
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = harness.list_tools()
            elif method == "tools/call":
                result = harness.call_tool(params)
            elif method == "resources/list":
                result = {"resources": []}
            elif method == "prompts/list":
                result = {"prompts": []}
            else:
                _write(_jsonrpc_error(request_id, -32601, f"Method not found: {method}"))
                continue
            _write(_jsonrpc_result(request_id, result))
        except Exception as exc:  # pragma: no cover - defensive stderr path for Inspector diagnostics
            print(f"smart-mcp-inspector-harness error: {exc}", file=sys.stderr, flush=True)
            _write(_jsonrpc_error(request_id, -32603, "Internal error"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())