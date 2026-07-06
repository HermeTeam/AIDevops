from __future__ import annotations

import os

from smart_mcp_control_plane.domain.models import (
    McpServer,
    McpServerConnectionState,
    PolicyDecisionType,
    PolicyMode,
    Tool,
    ToolCapsule,
    ToolMutability,
    ToolOutput,
    ToolRiskLevel,
    ToolStatus,
)
from smart_mcp_control_plane.services.mcp_client import McpClient, McpClientError, McpConnectionClosed, McpTimeout


_PLACEHOLDER_VALUES = {
    "your-aws-profile",
    "your-aws-region",
    "your-profile-name",
    "your-function-prefix",
    "your-function-tag-key",
    "your-function-tag-value",
    "your-function-tag-for-input-schema",
    "your-function-list",
    "your-kendra-index-id",
    "your-kendra-role-arn",
    "your-iam-role-to-list",
    "your-qbusiness-app-id",
    "your-user-id",
    "you-first-function",
    "your-second-function",
    "/path/to/ecs-mcp-server.log",
    "your-aws-account-id",
    "your-cloudformation-stack-name",
    "your-parameter-name",
    "your-instance-id",
    "your-s3-bucket-name",
}


def _resolve_server_env(env: dict[str, str]) -> dict[str, str]:
    resolved = dict(env)

    aws_profile = os.environ.get("AWS_PROFILE", "default")
    aws_region = os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))
    do_token = os.environ.get("DIGITALOCEAN_API_TOKEN", os.environ.get("DO_API_TOKEN", ""))

    for key, value in resolved.items():
        if value.lower() in _PLACEHOLDER_VALUES or value.lower().startswith("your-"):
            if "profile" in key.lower():
                resolved[key] = aws_profile
            elif key in ("AWS_REGION", "AWS_DEFAULT_REGION"):
                resolved[key] = aws_region
            elif key in ("DIGITALOCEAN_API_TOKEN", "DO_API_TOKEN"):
                resolved[key] = do_token
            elif key == "FASTMCP_LOG_FILE":
                resolved[key] = "/tmp/mcp-server.log"
            else:
                resolved[key] = ""

    for ek, ev in os.environ.items():
        if ek in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
                  "AWS_REGION", "AWS_DEFAULT_REGION", "AWS_PROFILE", "AWS_ENDPOINT_URL",
                  "DIGITALOCEAN_API_TOKEN", "DO_API_TOKEN"):
            if ek not in resolved:
                resolved[ek] = ev

    return resolved


def _resolve_headers(headers: dict[str, str]) -> dict[str, str]:
    resolved = dict(headers)
    do_token = os.environ.get("DIGITALOCEAN_API_TOKEN", os.environ.get("DO_API_TOKEN", ""))
    for key, value in resolved.items():
        if value == "Bearer <your_api_token>" and do_token:
            resolved[key] = f"Bearer {do_token}"
    return resolved


PROVIDER_RISK_LEVELS: dict[str, ToolRiskLevel] = {
    "read": ToolRiskLevel.l1,
    "plan": ToolRiskLevel.l2,
    "mutate": ToolRiskLevel.l4,
}

PROVIDER_MUTABILITY_MAP: dict[str, ToolMutability] = {
    "read": ToolMutability.read,
    "plan": ToolMutability.plan,
    "mutate": ToolMutability.mutate,
}


def _infer_risk_level(tool_name: str, description: str) -> ToolRiskLevel:
    name_lower = tool_name.lower()
    desc_lower = description.lower()
    if any(kw in name_lower or kw in desc_lower for kw in ("delete", "remove", "destroy", "terminate", "kill")):
        return ToolRiskLevel.l5
    if any(kw in name_lower or kw in desc_lower for kw in ("apply", "deploy", "create", "update", "write", "modify", "put", "post")):
        return ToolRiskLevel.l4
    if any(kw in name_lower or kw in desc_lower for kw in ("generate", "plan", "dry_run", "validate", "review", "analyze")):
        return ToolRiskLevel.l2
    return ToolRiskLevel.l1


def _infer_mutability(tool_name: str, description: str) -> ToolMutability:
    name_lower = tool_name.lower()
    desc_lower = description.lower()
    if any(kw in name_lower or kw in desc_lower for kw in ("delete", "remove", "destroy", "terminate", "kill")):
        return ToolMutability.mutate
    if any(kw in name_lower or kw in desc_lower for kw in ("apply", "deploy", "create", "update", "write", "modify", "put", "post")):
        return ToolMutability.mutate
    if any(kw in name_lower or kw in desc_lower for kw in ("generate", "plan", "dry_run", "validate")):
        return ToolMutability.plan
    return ToolMutability.read


def _extract_tags(server: McpServer, tool_name: str, description: str) -> list[str]:
    tags = [server.provider, server.catalog_id]
    name_lower = tool_name.lower()
    desc_lower = description.lower()
    if "lambda" in name_lower or "lambda" in desc_lower:
        tags.append("serverless")
    if "eks" in name_lower or "kubernetes" in desc_lower or "k8s" in desc_lower:
        tags.append("kubernetes")
    if "ecs" in name_lower or "container" in desc_lower:
        tags.append("container")
    if "iam" in name_lower or "iam" in desc_lower:
        tags.append("iam")
    if "cost" in name_lower or "cost" in desc_lower or "pricing" in desc_lower:
        tags.append("cost")
    if "security" in name_lower or "security" in desc_lower:
        tags.append("security")
    if "terraform" in name_lower or "iac" in desc_lower:
        tags.append("iac")
    return tags


def _tool_from_discovery(server: McpServer, raw_tool: dict) -> Tool:
    name = raw_tool.get("name", "unknown")
    description = raw_tool.get("description", "")
    return Tool(
        id=f"{server.mcp_server_key}.{name}",
        name=name,
        description=description,
        provider=server.provider,
        category=server.catalog_id,
        risk_level=_infer_risk_level(name, description),
        required_permissions=[],
        mutability=_infer_mutability(name, description),
        supported_modes=[PolicyMode.read_only, PolicyMode.plan_only],
        tags=_extract_tags(server, name, description),
        input_schema=raw_tool.get("inputSchema", {}),
        output_schema={},
        version="1.0.0",
        status=ToolStatus.active,
    )


class ServerManager:
    def __init__(self) -> None:
        self._clients: dict[str, McpClient] = {}

    def connect(self, server: McpServer, env_overrides: dict[str, str] | None = None) -> McpServer:
        if server.connection_state == McpServerConnectionState.connected:
            return server

        server.connection_state = McpServerConnectionState.connecting
        server.connection_error = None

        resolved_env = _resolve_server_env(server.env)
        if env_overrides:
            resolved_env.update(env_overrides)
        resolved_headers = _resolve_headers(server.headers)

        try:
            if server.transport.value == "http":
                client = McpClient.http(server.url or "", resolved_headers, timeout_seconds=30.0)
            elif server.transport.value == "remote_via_proxy":
                client = McpClient.stdio(server.command or "uvx", server.args, resolved_env, connect_timeout=3.0)
            else:
                client = McpClient.stdio(server.command or "uvx", server.args, resolved_env, connect_timeout=3.0)
        except Exception as exc:
            server.connection_state = McpServerConnectionState.error
            server.connection_error = f"Failed to start transport: {exc}"
            return server

        self._clients[server.catalog_id] = client

        try:
            init_result = client.initialize()
            server_info = init_result.get("result", {}).get("serverInfo", {})
            server.name = server_info.get("name", server.name)
            server.connection_state = McpServerConnectionState.connected
            server.connection_error = None
        except (McpClientError, McpConnectionClosed, McpTimeout) as exc:
            server.connection_state = McpServerConnectionState.error
            server.connection_error = str(exc)
            self._clients.pop(server.catalog_id, None)
        except Exception as exc:
            server.connection_state = McpServerConnectionState.error
            server.connection_error = f"Unexpected error during initialization: {exc}"
            self._clients.pop(server.catalog_id, None)

        return server

    def disconnect(self, server_id: str) -> None:
        client = self._clients.pop(server_id, None)
        if client:
            client.close()

    def discover_tools(self, server: McpServer) -> list[Tool]:
        if server.connection_state != McpServerConnectionState.connected:
            self.connect(server)
        if server.connection_state != McpServerConnectionState.connected:
            return []

        client = self._clients.get(server.catalog_id)
        if client is None:
            return []

        try:
            raw_tools = client.list_tools()
        except (McpClientError, McpConnectionClosed, McpTimeout):
            server.connection_state = McpServerConnectionState.error
            server.connection_error = "Failed to list tools"
            return []

        tools = [_tool_from_discovery(server, raw) for raw in raw_tools]
        server.discovered_tool_ids = [t.id for t in tools]
        return tools

    def call_tool(self, server: McpServer, tool_name: str, arguments: dict, capsule: ToolCapsule) -> ToolOutput:
        if server.connection_state != McpServerConnectionState.connected:
            self.connect(server)

        client = self._clients.get(server.catalog_id)
        if client is None:
            from smart_mcp_control_plane.services.errors import forbidden
            raise forbidden("server_disconnected", f"MCP server {server.name} is not connected.")

        try:
            result = client.call_tool(tool_name, arguments)
        except (McpClientError, McpConnectionClosed, McpTimeout) as exc:
            server.connection_state = McpServerConnectionState.error
            server.connection_error = str(exc)
            from smart_mcp_control_plane.services.errors import forbidden
            raise forbidden("tool_call_failed", f"MCP server tool call failed: {exc}")

        content = result.get("content", [])
        text_content = ""
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_content += item.get("text", "")
        if not text_content:
            text_content = f"Tool {tool_name} returned {len(content)} content items."

        is_error = result.get("isError", False)
        return ToolOutput(
            status="error" if is_error else "ok",
            summary=text_content[:500] if text_content else f"Tool {tool_name} executed",
            data=result,
            evidence=[f"MCP server: {server.name}, tool: {tool_name}"],
            warnings=[] if not is_error else ["Tool reported an error through MCP server."],
            policy_decision=PolicyDecisionType.allowed,
            audit_event_id="pending",
        )
