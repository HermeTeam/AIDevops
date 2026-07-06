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


SESSION_CONTROL_TOOL_NAMES = [
    "getMoreContext",
    "capsule.list_tools",
    "capsulelist_tools",
    "capsule_list_tools",
    "capsule__list_tool",
    "capsule.call_tool",
    "capsulecall_tool",
    "smartmcp.confirm_tool_call",
    "smartmcpconfirm_tool_call",
    "smartmcp_confirm_tool_call",
]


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
    assert response.json()["result"]["capabilities"]["tools"]["listChanged"] is True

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
    assert [tool["name"] for tool in tools] == SESSION_CONTROL_TOOL_NAMES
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
    assert complete.json()["result"]["structuredContent"]["data"]["artifactId"]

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
    assert structured["summary"] != "Architecture summary unavailable."


def test_http_bridge_tools_allow_static_registry_clients(static_client):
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

    bridge_list = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/call", {"name": "capsule.list_tools", "arguments": {}}),
    )
    assert bridge_list.status_code == 200
    bridge_payload = bridge_list.json()["result"]["structuredContent"]
    assert bridge_payload["status"] == "ok"
    assert bridge_payload["data"]["state"] == "capsule_ready"
    listed_names = [tool["name"] for tool in bridge_payload["data"]["tools"]]
    assert "planning.generate_architecture" in listed_names
    assert "aws.apply_terraform" not in listed_names

    bridge_call = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "tools/call",
            {
                "name": "capsule.call_tool",
                "arguments": {"tool_name": "planning.generate_architecture", "arguments": {}},
            },
        ),
    )
    assert bridge_call.status_code == 200
    structured = bridge_call.json()["result"]["structuredContent"]
    assert structured["status"] == "ok"
    assert structured["policy_decision"] == "allowed"
    assert structured["summary"] != "Architecture summary unavailable."


def test_http_compact_confirm_tool_alias_is_normalized(static_client):
    session_id = _initialize_session(static_client)
    _start_context(static_client, session_id)

    response = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "tools/call",
            {
                "name": "smartmcpconfirm_tool_call",
                "arguments": {
                    "confirmation_id": "missing",
                    "decision": "confirm",
                },
            },
        ),
    )

    assert response.status_code == 200
    error = response.json()["error"]
    assert error["data"]["reasonCode"] == "confirmation_not_found"


def test_http_capsule_call_tool_can_route_confirmation_tool(client):
    session_id = _initialize_session(client)
    tool = Tool(
        id="do.droplet-create.test",
        name="droplet-create",
        description="Create a DigitalOcean droplet.",
        provider="digital-ocean",
        category="digitalocean-droplets-remote-mcp-server",
        risk_level=ToolRiskLevel.l4,
        required_permissions=["digitalocean:write"],
        mutability=ToolMutability.mutate,
        supported_modes=[PolicyMode.plan_only, PolicyMode.review_first],
        tags=["dangerous", "droplet", "create"],
    )
    _make_capsule_ready_for_tool(client, session_id, tool)

    first_call = client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "tools/call",
            {
                "name": "capsulecall_tool",
                "arguments": {
                    "tool_name": tool.name,
                    "arguments": {"Name": "test-droplet", "Region": "fra1"},
                },
            },
        ),
    )
    assert first_call.status_code == 200
    confirmation_id = first_call.json()["result"]["structuredContent"]["data"]["confirmationId"]

    confirm_call = client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "tools/call",
            {
                "name": "capsulecall_tool",
                "arguments": {
                    "tool_name": "smartmcp.confirm_tool_call",
                    "arguments": {
                        "confirmation_id": confirmation_id,
                        "decision": "confirm",
                        "actor_type": "user",
                    },
                },
            },
        ),
    )

    assert confirm_call.status_code == 200
    structured = confirm_call.json()["result"]["structuredContent"]
    assert structured["status"] == "ok"
    assert structured["data"]["status"] == "confirmed"


def test_http_bridge_list_reports_pending_state_before_capsule(static_client):
    session_id = _initialize_session(static_client)
    _start_context(static_client, session_id)

    response = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/call", {"name": "capsule.list_tools", "arguments": {}}),
    )

    assert response.status_code == 200
    structured = response.json()["result"]["structuredContent"]
    assert structured["status"] == "ok"
    assert structured["data"]["state"] == "awaiting_context"
    assert structured["data"]["hasActiveCapsule"] is False
    assert structured["data"]["nextTool"] == "getMoreContext"
    assert structured["data"]["nextArguments"]["context_request_id"]
    assert structured["data"]["tools"] == []


def test_http_bridge_call_requires_capsule(static_client):
    session_id = _initialize_session(static_client)
    _start_context(static_client, session_id)

    response = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "tools/call",
            {
                "name": "capsule.call_tool",
                "arguments": {"tool_name": "planning.generate_architecture", "arguments": {}},
            },
        ),
    )

    assert response.status_code == 200
    assert response.json()["error"]["message"] == "Call getMoreContext first."


def test_http_alias_names_work_for_bridge_tools(static_client):
    session_id = _initialize_session(static_client)
    context_request_id = _start_context(static_client, session_id)

    bridge_list = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/call", {"name": "capsulelist_tools", "arguments": {}}),
    )

    assert bridge_list.status_code == 200
    pending = bridge_list.json()["result"]["structuredContent"]
    assert pending["data"]["nextTool"] == "getMoreContext"
    assert pending["data"]["nextArguments"]["context_request_id"] == context_request_id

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

    bridge_call = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "tools/call",
            {
                "name": "capsulecall_tool",
                "arguments": {"tool_name": "cost.estimate_monthly", "arguments": {}},
            },
        ),
    )

    assert bridge_call.status_code == 200
    structured = bridge_call.json()["result"]["structuredContent"]
    assert structured["status"] == "ok"
    assert structured["summary"] == "Generated monthly cost estimate."


def test_http_additional_legacy_list_aliases_work(static_client):
    session_id = _initialize_session(static_client)
    context_request_id = _start_context(static_client, session_id)

    for alias in ["capsule_list_tools", "capsule__list_tool"]:
        response = static_client.post(
            "/mcp",
            headers={"Mcp-Session-Id": session_id},
            json=_rpc_request("tools/call", {"name": alias, "arguments": {}}),
        )

        assert response.status_code == 200
        pending = response.json()["result"]["structuredContent"]
        assert pending["data"]["nextTool"] == "getMoreContext"
        assert pending["data"]["nextArguments"]["context_request_id"] == context_request_id


def test_http_get_more_context_generates_artifacts_for_cost_and_security(static_client):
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
                    "task_description": "Plan a FastAPI SaaS app with a public endpoint under 300 USD per month.",
                },
            },
        ),
    )
    assert complete.status_code == 200

    cost = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/call", {"name": "cost.estimate_monthly", "arguments": {}}),
    )
    assert cost.status_code == 200
    assert cost.json()["result"]["structuredContent"]["summary"] == "Generated monthly cost estimate."

    security = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/call", {"name": "security.review_plan", "arguments": {}}),
    )
    assert security.status_code == 200
    assert security.json()["result"]["structuredContent"]["summary"].startswith("Produced ")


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


def test_compacted_tool_name_resolution_via_direct_call(static_client):
    """Compacted names like 'planninggenerate_architecture' (dots stripped) should match
    'planning.generate_architecture' via the compacted name fallback in control_plane.call_tool."""
    session_id = _initialize_session(static_client)
    context_request_id = _start_context(static_client, session_id)

    # Complete getMoreContext to create a capsule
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

    # Call with compacted name (dots stripped)
    compacted_name = "planninggenerate_architecture"
    call_result = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request("tools/call", {"name": compacted_name, "arguments": {}}),
    )
    assert call_result.status_code == 200
    structured = call_result.json()["result"]["structuredContent"]
    assert structured["status"] == "ok"
    assert structured["policy_decision"] == "allowed"
    assert structured["summary"] != "Architecture summary unavailable."


def test_compacted_tool_name_resolution_via_bridge_call(static_client):
    """Compacted names should also work through the capsule.call_tool bridge."""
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

    # Call via capsule.call_tool bridge with compacted target_name
    bridge_call = static_client.post(
        "/mcp",
        headers={"Mcp-Session-Id": session_id},
        json=_rpc_request(
            "tools/call",
            {
                "name": "capsule.call_tool",
                "arguments": {"tool_name": "costestimatemonthly", "arguments": {}},
            },
        ),
    )
    assert bridge_call.status_code == 200
    structured = bridge_call.json()["result"]["structuredContent"]
    assert structured["status"] == "ok"
    assert structured["summary"] == "Generated monthly cost estimate."
