from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from smart_mcp_control_plane.domain.models import Tool  # noqa: E402
from smart_mcp_control_plane.services.bootstrap import build_app_state  # noqa: E402
from smart_mcp_control_plane.services.errors import ServiceError  # noqa: E402


PROTOCOL_VERSION = "2025-06-18"
PLAN_PROMPT = "Plan a FastAPI, Postgres, Redis, and S3 uploads SaaS on AWS under $300/month."
SESSION_ID = "inspector-cli-session"


class SmartMcpInspectorHarness:
    """Minimal stdio MCP adapter used only by MCP Inspector CLI tests."""

    def __init__(self) -> None:
        self.app_state = build_app_state()
        self.capsule, self.artifact = self.app_state.service.plan(prompt=PLAN_PROMPT, session_id=SESSION_ID)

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
        tools = self.app_state.service.list_tools(self.capsule.id)
        return {"tools": [self._to_mcp_tool(tool) for tool in tools]}

    def call_tool(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str):
            return self._tool_error("invalid_tool_arguments", "Tool name must be a string.")
        if not isinstance(arguments, dict):
            return self._tool_error("invalid_tool_arguments", "Tool arguments must be an object.")

        try:
            output = self.app_state.service.call_tool(
                capsule_id=self.capsule.id,
                tool_name=name,
                arguments=arguments,
            )
        except ServiceError as exc:
            return self._tool_error(exc.reason_code, exc.message)

        payload = output.model_dump(mode="json")
        return {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, sort_keys=True)}],
            "structuredContent": payload,
            "isError": False,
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
                "destructiveHint": False,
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
