from __future__ import annotations

import asyncio
from datetime import timedelta

from smart_mcp_control_plane.domain.models import (
    IntentClassificationResult,
    PolicyMode,
    SessionToolContextStatus,
    Tool,
    ToolMutability,
    ToolRiskLevel,
    utc_now,
)


def _rpc_request(method: str, params: dict | None = None, request_id: int | None = 1) -> dict[str, object]:
    payload: dict[str, object] = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        payload["params"] = params
    if request_id is not None:
        payload["id"] = request_id
    return payload


def _initialize_session(client) -> str:
    response = client.post("/mcp", json=_rpc_request("initialize", {}))
    assert response.status_code == 200
    session_id = response.headers["Mcp-Session-Id"]
    assert response.json()["result"]["capabilities"]["completions"] == {}

    initialized = client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("notifications/initialized", {}, request_id=None),
    )
    assert initialized.status_code == 202
    return session_id


def _start_context(client, session_id: str) -> str:
    response = client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/list", {}),
    )
    assert response.status_code == 200
    tools = response.json()["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["getMoreContext"]
    return client.app.state.app_state.service.store.session_profiles[session_id].current_context_request_id


def _make_capsule_ready_for_tool(client, session_id: str, tool: Tool) -> str:
    app_state = client.app.state.app_state
    app_state.service.store.tool_registry[tool.id] = tool
    profile, _, _ = app_state.tool_context_orchestrator.start_context_request(session_id)
    capsule = app_state.service.create_capsule_from_intent(
        session_id=session_id,
        prompt="Plan a workload.",
        intent=IntentClassificationResult(
            intent="architecture_planning",
            cloud_provider="aws",
            workload_type="saas_web_app",
            risk_mode=PolicyMode.plan_only,
            confidence=0.9,
        ),
        selected_tools=[tool],
        hidden_tools=[],
        replacement_of=profile.current_capsule_id,
    )
    profile.status = SessionToolContextStatus.capsule_ready
    profile.current_capsule_id = capsule.id
    profile.updated_at = utc_now()
    return capsule.id


def test_initialize_and_initialized_handshake(static_client):
    session_id = _initialize_session(static_client)

    assert session_id
    handler = static_client.app.state.mcp_http_handler
    assert session_id in handler._initialized_sessions


def test_tools_list_requires_initialized_in_strict_mode(static_client):
    response = static_client.post("/mcp", json=_rpc_request("initialize", {}))
    session_id = response.headers["Mcp-Session-Id"]

    tools_response = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/list", {}),
    )

    assert tools_response.status_code == 400
    assert tools_response.json()["error"]["message"] == "Session not initialized. Send notifications/initialized first."


def test_http_mcp_flow_creates_capsule_and_calls_tool(static_client):
    session_id = _initialize_session(static_client)
    context_request_id = _start_context(static_client, session_id)

    complete = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "tools/call",
            {
                "name": "getMoreContext",
                "arguments": {
                    "context_request_id": context_request_id,
                    "task_description": "Plan a FastAPI SaaS app on AWS under 300 USD per month.",
                },
            },
        ),
    )
    assert complete.status_code == 200
    assert complete.json()["result"]["structuredContent"]["status"] == "ok"

    tools_after = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/list", {}),
    )
    tool_names = [tool["name"] for tool in tools_after.json()["result"]["tools"]]
    assert "planning.generate_architecture" in tool_names
    assert "aws.apply_terraform" not in tool_names

    call_result = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/call", {"name": "planning.generate_architecture", "arguments": {}}),
    )
    assert call_result.status_code == 200
    structured = call_result.json()["result"]["structuredContent"]
    assert structured["status"] == "ok"
    assert structured["policy_decision"] == "allowed"


def test_completion_for_get_more_context_returns_current_request_id(static_client):
    session_id = _initialize_session(static_client)
    context_request_id = _start_context(static_client, session_id)

    response = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "completion/complete",
            {
                "ref": {"type": "ref/tool", "name": "getMoreContext"},
                "argument": {"name": "context_request_id", "value": context_request_id[:8]},
            },
        ),
    )

    assert response.status_code == 200
    assert response.json()["result"]["completion"]["values"] == [context_request_id]


def test_completion_for_visible_tool_uses_enum_values(static_client):
    session_id = _initialize_session(static_client)
    tool = Tool(
        id="test.enum.tool",
        name="test.enum.tool",
        description="A test tool with enum input.",
        provider="internal",
        category="planning",
        risk_level=ToolRiskLevel.l1,
        required_permissions=[],
        mutability=ToolMutability.plan,
        supported_modes=[PolicyMode.plan_only],
        input_schema={
            "type": "object",
            "properties": {"region": {"type": "string", "enum": ["us-east-1", "eu-west-1", "ap-southeast-1"]}},
        },
    )
    _make_capsule_ready_for_tool(static_client, session_id, tool)

    response = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "completion/complete",
            {
                "ref": {"type": "ref/tool", "name": tool.name},
                "argument": {"name": "region", "value": "eu"},
            },
        ),
    )

    assert response.status_code == 200
    assert response.json()["result"]["completion"]["values"] == ["eu-west-1"]


def test_completion_for_boolean_argument_returns_true_false(static_client):
    session_id = _initialize_session(static_client)
    tool = Tool(
        id="test.bool.tool",
        name="test.bool.tool",
        description="A test tool with boolean input.",
        provider="internal",
        category="planning",
        risk_level=ToolRiskLevel.l1,
        required_permissions=[],
        mutability=ToolMutability.plan,
        supported_modes=[PolicyMode.plan_only],
        input_schema={
            "type": "object",
            "properties": {"enabled": {"type": "boolean"}},
        },
    )
    _make_capsule_ready_for_tool(static_client, session_id, tool)

    response = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "completion/complete",
            {
                "ref": {"type": "ref/tool", "name": tool.name},
                "argument": {"name": "enabled", "value": ""},
            },
        ),
    )

    assert response.status_code == 200
    assert response.json()["result"]["completion"]["values"] == ["true", "false"]


def test_completion_does_not_expose_tool_outside_current_capsule(static_client):
    session_id = _initialize_session(static_client)
    visible_tool = Tool(
        id="test.visible.tool",
        name="test.visible.tool",
        description="Visible tool.",
        provider="internal",
        category="planning",
        risk_level=ToolRiskLevel.l1,
        required_permissions=[],
        mutability=ToolMutability.plan,
        supported_modes=[PolicyMode.plan_only],
    )
    hidden_tool = Tool(
        id="test.hidden.tool",
        name="test.hidden.tool",
        description="Not in capsule.",
        provider="internal",
        category="planning",
        risk_level=ToolRiskLevel.l1,
        required_permissions=[],
        mutability=ToolMutability.plan,
        supported_modes=[PolicyMode.plan_only],
        input_schema={"type": "object", "properties": {"mode": {"enum": ["a", "b"]}}},
    )
    app_state = static_client.app.state.app_state
    app_state.service.store.tool_registry[hidden_tool.id] = hidden_tool
    _make_capsule_ready_for_tool(static_client, session_id, visible_tool)

    response = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "completion/complete",
            {
                "ref": {"type": "ref/tool", "name": hidden_tool.name},
                "argument": {"name": "mode", "value": ""},
            },
        ),
    )

    assert response.status_code == 200
    assert response.json()["result"]["completion"]["values"] == []


def test_delete_session_terminates_and_records_audit(static_client):
    session_id = _initialize_session(static_client)
    _start_context(static_client, session_id)

    deleted = static_client.delete("/mcp", headers={"Mcp-Session-Id": session_id})
    assert deleted.status_code == 200

    after_delete = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/list", {}),
    )
    assert after_delete.status_code == 404

    events = static_client.app.state.app_state.service.list_audit_events()
    assert any(event.event_type == "session_terminated" for event in events)


def test_cleanup_skips_locked_session(static_client):
    session_id = _initialize_session(static_client)
    handler = static_client.app.state.mcp_http_handler
    handler._session_created_at[session_id] = utc_now() - timedelta(minutes=handler.session_ttl_minutes + 1)

    class LockedSession:
        def locked(self) -> bool:
            return True

    handler._session_locks[session_id] = LockedSession()  # type: ignore[assignment]

    removed = asyncio.run(handler.cleanup_expired_sessions())

    assert removed == 0
    assert session_id in handler._session_created_at


def test_get_mcp_sse_stream_errors(static_client):
    # GET with invalid session ID returns 404
    response = static_client.get("/mcp", headers={"Mcp-Session-Id": "nonexistent"})
    assert response.status_code == 404


def test_get_mcp_sse_stream_handler(static_client):
    """Verify SSE streaming is configured correctly by testing the handler directly."""
    import asyncio

    handler = static_client.app.state.mcp_http_handler

    # GET without session ID should return 200 (anonymous SSE, spec-compliant)
    status, headers, generator = asyncio.run(handler.handle_get({}))
    assert status == 200
    assert headers["Content-Type"] == "text/event-stream"
    assert generator is not None
    first_event = asyncio.run(generator.__anext__())
    assert b"event: endpoint" in first_event

    # GET with valid session ID should also return 200 with SSE
    session_id = _initialize_session(static_client)
    status, headers, generator = asyncio.run(handler.handle_get({"Mcp-Session-Id": session_id}))
    assert status == 200
    assert headers["Content-Type"] == "text/event-stream"
    assert headers["Cache-Control"] == "no-cache, no-transform"
    assert headers["Connection"] == "keep-alive"
    assert headers["X-Accel-Buffering"] == "no"
    assert generator is not None

    # Read the first SSE event (endpoint event)
    first_event = asyncio.run(generator.__anext__())
    assert b"event: endpoint" in first_event
    assert b"/mcp" in first_event
