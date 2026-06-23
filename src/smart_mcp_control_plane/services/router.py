from __future__ import annotations

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.domain.models import GatedTool, HiddenTool, PolicyDecisionType, Tool, Workspace
from smart_mcp_control_plane.services.policy import PolicyEngine


class SmartToolRouter:
    def __init__(self, policy_engine: PolicyEngine, max_visible_tools: int = 5) -> None:
        self.policy_engine = policy_engine
        self.max_visible_tools = max_visible_tools

    def route(
        self,
        workspace: Workspace,
        tools: list[Tool],
        intent: str,
        workload_type: str,
        cloud_provider: str = "",
    ) -> tuple[list[Tool], list[GatedTool], list[HiddenTool]]:
        scored_tools: list[tuple[int, Tool]] = []
        gated_tools: list[GatedTool] = []
        hidden_tools: list[HiddenTool] = []
        mandatory_categories = self._mandatory_categories_for(intent)

        intent_keywords = {intent, workload_type, cloud_provider, "plan", "terraform", "cost", "security"}
        for tool in tools:
            decision = self.policy_engine.evaluate(workspace, tool)
            if decision.decision in {PolicyDecisionType.confirmation_required, PolicyDecisionType.approval_required} and settings.dangerous_tools_visible_with_gates:
                gated_tools.append(
                    GatedTool(
                        tool_id=tool.id,
                        name=tool.name,
                        decision=decision.decision,
                        reason_code=decision.reason_code,
                        human_reason=decision.human_reason,
                        risk_level=decision.risk_level,
                        required_confirmation=decision.decision == PolicyDecisionType.confirmation_required,
                        required_approval=decision.decision == PolicyDecisionType.approval_required,
                    )
                )
                continue
            if decision.decision != PolicyDecisionType.allowed:
                hidden_tools.append(
                    HiddenTool(
                        tool_id=tool.id,
                        name=tool.name,
                        reason_code=decision.reason_code,
                        human_reason=decision.human_reason,
                    )
                )
                continue

            score = sum(1 for tag in tool.tags if tag in intent_keywords)
            if cloud_provider and tool.provider == cloud_provider:
                score += 25
            if tool.category in mandatory_categories:
                score += 10
            if tool.provider == "internal":
                score += 100
            scored_tools.append((score, tool))

        scored_tools.sort(key=lambda item: (-item[0], item[1].name))
        selected_tools = [tool for _, tool in scored_tools[: self.max_visible_tools]]
        return selected_tools, gated_tools, hidden_tools

    def _mandatory_categories_for(self, intent: str) -> set[str]:
        if intent == "architecture_planning":
            return {"planning", "iac", "cost", "security"}
        if intent == "security_review":
            return {"security", "approval", "discovery"}
        if intent == "cost_estimate":
            return {"cost", "planning", "discovery"}
        return set()
