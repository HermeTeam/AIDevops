from __future__ import annotations

from smart_mcp_control_plane.domain.models import (
    PolicyDecision,
    PolicyDecisionType,
    PolicyMode,
    Tool,
    ToolMutability,
    ToolRiskLevel,
    Workspace,
)


class PolicyEngine:
    def evaluate(self, workspace: Workspace, tool: Tool) -> PolicyDecision:
        if tool.status.value != "active":
            return PolicyDecision(
                tool_id=tool.id,
                decision=PolicyDecisionType.blocked,
                reason_code="tool_disabled",
                human_reason="Инструмент отключен или устарел.",
                risk_level=tool.risk_level,
            )

        if tool.mutability == ToolMutability.mutate:
            return PolicyDecision(
                tool_id=tool.id,
                decision=PolicyDecisionType.hidden,
                reason_code="dangerous_tool_hidden",
                human_reason="Mutating tool скрыт по умолчанию в plan-only модели.",
                risk_level=tool.risk_level,
            )

        if workspace.policy_mode == PolicyMode.read_only and tool.mutability != ToolMutability.read:
            return PolicyDecision(
                tool_id=tool.id,
                decision=PolicyDecisionType.blocked,
                reason_code="workspace_read_only",
                human_reason="Workspace находится в read-only режиме.",
                risk_level=tool.risk_level,
            )

        if tool.risk_level in {ToolRiskLevel.l4, ToolRiskLevel.l5}:
            return PolicyDecision(
                tool_id=tool.id,
                decision=PolicyDecisionType.hidden,
                reason_code="risk_too_high",
                human_reason="Инструмент скрыт из-за высокого риска для MVP.",
                risk_level=tool.risk_level,
            )

        if workspace.policy_mode == PolicyMode.plan_only and tool.category == "approval":
            return PolicyDecision(
                tool_id=tool.id,
                decision=PolicyDecisionType.allowed,
                reason_code="governance_allowed",
                human_reason="Approval tool разрешен как governance-only workflow.",
                risk_level=tool.risk_level,
            )

        return PolicyDecision(
            tool_id=tool.id,
            decision=PolicyDecisionType.allowed,
            reason_code="allowed_by_policy",
            human_reason="Инструмент соответствует policy mode и risk boundary.",
            risk_level=tool.risk_level,
        )
