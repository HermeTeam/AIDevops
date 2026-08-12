from __future__ import annotations

from smart_mcp_control_plane.domain.cost_analysis import CostSpikeAnalysisRequest
from smart_mcp_control_plane.domain.models import PolicyDecisionType, ToolOutput
from smart_mcp_control_plane.services.cost_spike_analyzer import CostSpikeAnalyzer
from smart_mcp_control_plane.services.errors import ServiceError


def execute_cost_spike_analyzer(
    analyzer: CostSpikeAnalyzer,
    workspace_id: str,
    arguments: dict,
) -> ToolOutput:
    try:
        req = CostSpikeAnalysisRequest(
            workspace_id=arguments.get("workspace_id", workspace_id),
            current_period_key=arguments.get("current_period_key", "last_7_days"),
            comparison_period_keys=arguments.get("comparison_period_keys", ["last_30_days", "last_90_days"]),
            max_causes=arguments.get("max_causes", 5),
        )
        result = analyzer.analyze(req)
        return ToolOutput(
            status="ok",
            summary=f"Cost spike analysis complete. Delta=${result.total_delta:+.2f}. {len(result.top_causes)} cause(s).",
            data=result.model_dump(mode="json"),
            evidence=[c.claim for c in result.top_causes],
            warnings=[f"Monthly impact: ${result.estimated_monthly_impact}"] if result.estimated_monthly_impact else [],
            policy_decision=PolicyDecisionType.allowed,
            audit_event_id="pending",
        )
    except (ValueError, TypeError) as exc:
        raise ServiceError("cost_analysis_failed", str(exc), 422) from exc
