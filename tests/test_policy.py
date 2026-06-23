from smart_mcp_control_plane.domain.models import PolicyMode, Tool, ToolMutability, ToolRiskLevel, ToolStatus, Workspace
from smart_mcp_control_plane.services.policy import PolicyEngine


def _tool(*, risk: ToolRiskLevel, mutability: ToolMutability, status: ToolStatus = ToolStatus.active) -> Tool:
    return Tool(
        id=f"tool-{risk.value}-{mutability.value}",
        name=f"tool.{risk.value}.{mutability.value}",
        description="test tool",
        provider="test",
        category="test",
        risk_level=risk,
        required_permissions=[],
        mutability=mutability,
        supported_modes=[PolicyMode.plan_only, PolicyMode.review_first],
        status=status,
    )


def _workspace(mode: PolicyMode = PolicyMode.plan_only) -> Workspace:
    return Workspace(organization_id="org", name="workspace", policy_mode=mode)


def test_policy_allows_safe_read_and_plan_tools():
    engine = PolicyEngine()

    assert engine.evaluate(_workspace(), _tool(risk=ToolRiskLevel.l1, mutability=ToolMutability.read)).decision == "allowed"
    assert engine.evaluate(_workspace(), _tool(risk=ToolRiskLevel.l2, mutability=ToolMutability.plan)).decision == "allowed"


def test_policy_gates_l4_mutating_tools_with_confirmation():
    decision = PolicyEngine().evaluate(_workspace(), _tool(risk=ToolRiskLevel.l4, mutability=ToolMutability.mutate))

    assert decision.decision == "confirmation_required"
    assert decision.reason_code == "confirmation_required_for_dangerous_tool"


def test_policy_requires_approval_for_l5_tools():
    decision = PolicyEngine().evaluate(_workspace(), _tool(risk=ToolRiskLevel.l5, mutability=ToolMutability.mutate))

    assert decision.decision == "approval_required"
    assert decision.reason_code == "approval_required_for_l5_tool"


def test_policy_blocks_non_read_tools_in_read_only_workspace():
    decision = PolicyEngine().evaluate(_workspace(PolicyMode.read_only), _tool(risk=ToolRiskLevel.l2, mutability=ToolMutability.plan))

    assert decision.decision == "blocked"
    assert decision.reason_code == "workspace_read_only"
