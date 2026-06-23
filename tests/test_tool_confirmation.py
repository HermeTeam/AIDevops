from smart_mcp_control_plane.domain.models import (
    GatedTool,
    IntentClassificationResult,
    PolicyDecisionType,
    PolicyMode,
    Tool,
    ToolMutability,
    ToolRiskLevel,
)
from smart_mcp_control_plane.services.tool_confirmation import CONFIRMATION_ARGUMENT_KEY, canonical_arguments_hash


def _mutating_inventory_tool() -> Tool:
    return Tool(
        id="aws.read_inventory.mutating-test",
        name="aws.read_inventory",
        description="Mutating wrapper used to test confirmation enforcement while reusing a safe implementation.",
        provider="aws",
        category="execution",
        risk_level=ToolRiskLevel.l4,
        required_permissions=["aws:Mutate"],
        mutability=ToolMutability.mutate,
        supported_modes=[PolicyMode.review_first],
        tags=["dangerous", "test"],
    )


def _create_gated_capsule(client, tool: Tool) -> str:
    app_state = client.app.state.app_state
    app_state.service.store.tool_registry[tool.id] = tool
    capsule = app_state.service.create_capsule_from_intent(
        session_id="confirmation-session",
        prompt="Test confirmation flow",
        intent=IntentClassificationResult(
            intent="cloud_inventory",
            cloud_provider="aws",
            workload_type="test",
            risk_mode=PolicyMode.plan_only,
            confidence=0.9,
        ),
        selected_tools=[],
        gated_tools=[
            GatedTool(
                tool_id=tool.id,
                name=tool.name,
                decision=PolicyDecisionType.confirmation_required,
                reason_code="confirmation_required_for_dangerous_tool",
                human_reason="Test confirmation gate.",
                risk_level=tool.risk_level,
                required_confirmation=True,
            )
        ],
        hidden_tools=[],
    )
    return capsule.id


def test_canonical_arguments_hash_is_order_stable():
    assert canonical_arguments_hash({"b": 2, "a": 1}) == canonical_arguments_hash({"a": 1, "b": 2})


def test_dangerous_tool_requires_confirmation_then_executes_once(client):
    tool = _mutating_inventory_tool()
    capsule_id = _create_gated_capsule(client, tool)

    first_call = client.post(
        f"/mcp/tools/call/{capsule_id}",
        json={"tool_name": tool.name, "arguments": {"region": "us-east-1"}},
    )
    assert first_call.status_code == 200
    result = first_call.json()["result"]
    assert result["status"] == "confirmation_required"
    assert result["policy_decision"] == "confirmation_required"
    confirmation_id = result["data"]["confirmationId"]

    confirmation_detail = client.get(f"/api/tool-confirmations/{confirmation_id}")
    assert confirmation_detail.status_code == 200
    assert confirmation_detail.json()["confirmation"]["status"] == "pending"

    confirm = client.post(f"/api/tool-confirmations/{confirmation_id}/confirm", json={"actor_type": "user"})
    assert confirm.status_code == 200
    assert confirm.json()["confirmation"]["status"] == "confirmed"

    confirmed_call = client.post(
        f"/mcp/tools/call/{capsule_id}",
        json={"tool_name": tool.name, "arguments": {"region": "us-east-1", CONFIRMATION_ARGUMENT_KEY: confirmation_id}},
    )
    assert confirmed_call.status_code == 200
    confirmed_result = confirmed_call.json()["result"]
    assert confirmed_result["status"] == "ok"
    assert confirmed_result["policy_decision"] == "allowed"

    replay = client.post(
        f"/mcp/tools/call/{capsule_id}",
        json={"tool_name": tool.name, "arguments": {"region": "us-east-1", CONFIRMATION_ARGUMENT_KEY: confirmation_id}},
    )
    assert replay.status_code == 403
    assert replay.json()["detail"]["reasonCode"] == "confirmation_not_confirmed"


def test_confirmation_reject_blocks_execution(client):
    tool = _mutating_inventory_tool()
    capsule_id = _create_gated_capsule(client, tool)
    first_call = client.post(f"/mcp/tools/call/{capsule_id}", json={"tool_name": tool.name, "arguments": {}})
    confirmation_id = first_call.json()["result"]["data"]["confirmationId"]

    reject = client.post(f"/api/tool-confirmations/{confirmation_id}/reject", json={"actor_type": "user"})
    assert reject.status_code == 200
    assert reject.json()["confirmation"]["status"] == "rejected"

    blocked = client.post(
        f"/mcp/tools/call/{capsule_id}",
        json={"tool_name": tool.name, "arguments": {CONFIRMATION_ARGUMENT_KEY: confirmation_id}},
    )
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["reasonCode"] == "confirmation_not_confirmed"


def test_agent_confirmation_is_rejected_by_default(client):
    tool = _mutating_inventory_tool()
    capsule_id = _create_gated_capsule(client, tool)
    first_call = client.post(f"/mcp/tools/call/{capsule_id}", json={"tool_name": tool.name, "arguments": {}})
    confirmation_id = first_call.json()["result"]["data"]["confirmationId"]

    confirm = client.post(f"/api/tool-confirmations/{confirmation_id}/confirm", json={"actor_type": "agent", "actor_id": "agent-1"})
    assert confirm.status_code == 403
    assert confirm.json()["detail"]["reasonCode"] == "agent_confirmation_disabled"
