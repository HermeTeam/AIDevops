from __future__ import annotations

from dataclasses import dataclass

from smart_mcp_control_plane.domain.models import CostEstimate, IntentClassificationResult, SecurityFinding


@dataclass(frozen=True)
class ProviderPlanningProfile:
    provider_id: str
    display_name: str
    default_region: str
    compute_service: str
    database_service: str
    cache_service: str
    object_storage_service: str
    edge_service: str
    supported_workload_types: tuple[str, ...] = ("saas_web_app", "ai_backend", "media_upload_app")

    def terraform_for(self, intent: IntentClassificationResult) -> str:
        size = self._instance_size_for(intent)
        provider_name = self.provider_id.replace("-", "_")
        return f'''terraform {{
  required_version = ">= 1.6.0"
}}

provider "{provider_name}" {{
  region = "{self.default_region}"
}}

module "network" {{
  source = "./modules/network"
  provider_name = "{self.provider_id}"
}}

module "app" {{
  source          = "./modules/app_service"
  provider_name   = "{self.provider_id}"
  service_name    = "{intent.workload_type}"
  instance_class  = "{size}"
  compute_service = "{self.compute_service}"
}}
'''

    def cost_for(self, intent: IntentClassificationResult) -> CostEstimate:
        low, high = self._base_cost_range(intent)
        budget = intent.budget_limit_monthly
        return CostEstimate(
            monthly_estimate_low=low,
            monthly_estimate_high=high,
            assumptions=[
                f"{self.display_name} starter-region pricing baseline ({self.default_region})",
                "single-region starter topology",
                "read replica and CDN optimizations are excluded from MVP estimate",
            ],
            high_cost_components=[self.database_service, "data transfer", self.edge_service],
            budget_limit_monthly=budget,
            within_budget=None if budget is None else high <= budget,
        )

    def security_for(self, intent: IntentClassificationResult, prompt: str) -> list[SecurityFinding]:
        findings = [
            SecurityFinding(
                severity="medium",
                category="iam",
                summary=f"{self.display_name} service identity should remain least-privilege and environment-scoped.",
                evidence=f"Generated plan references {self.compute_service} execution identity and app roles.",
                recommended_action="Review identity and policy scope before merging infrastructure artifacts.",
                affected_entity=f"{self.provider_id}-service-identity",
            )
        ]
        if "public" in prompt.lower():
            findings.append(
                SecurityFinding(
                    severity="high",
                    category="public_exposure",
                    summary="Prompt requests public exposure; ingress and storage access must be reviewed explicitly.",
                    evidence="User prompt references public access semantics.",
                    recommended_action="Keep object storage private and expose traffic only through a controlled edge or load balancer layer.",
                    affected_entity=f"{self.provider_id}-public-surface",
                )
            )
        return findings

    def adr_for(self, intent: IntentClassificationResult, cost: CostEstimate, findings: list[SecurityFinding]) -> str:
        budget_line = (
            f"Budget target is ${intent.budget_limit_monthly}/month."
            if intent.budget_limit_monthly is not None
            else "No explicit budget target was provided."
        )
        return (
            f"Selected {self.display_name} {intent.workload_type} topology in plan-only mode. "
            f"Estimated monthly spend is ${cost.monthly_estimate_low:.0f}-${cost.monthly_estimate_high:.0f}. "
            f"{budget_line} Security review produced {len(findings)} findings for review-first governance."
        )

    def diagram_spec_for(self, intent: IntentClassificationResult) -> dict[str, object]:
        return {
            "nodes": [self.edge_service, self.compute_service, self.database_service, self.cache_service, self.object_storage_service],
            "provider": self.provider_id,
            "workloadType": intent.workload_type,
        }

    def _base_cost_range(self, intent: IntentClassificationResult) -> tuple[float, float]:
        if intent.workload_type == "ai_backend":
            return (280.0, 520.0)
        if intent.workload_type == "media_upload_app":
            return (145.0, 220.0)
        return (165.0, 245.0)

    def _instance_size_for(self, intent: IntentClassificationResult) -> str:
        return "small" if (intent.budget_limit_monthly or 9999) < 400 else "medium"
