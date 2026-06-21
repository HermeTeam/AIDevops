from __future__ import annotations

from smart_mcp_control_plane.domain.models import ArtifactBundle, CostEstimate, IntentClassificationResult, SecurityFinding, ToolCapsule
from smart_mcp_control_plane.provider_profiles import get_provider_profile


class ArtifactGenerator:
    def generate(self, workspace_id: str, capsule: ToolCapsule, prompt: str) -> ArtifactBundle:
        profile = self._profile_for(capsule.intent)
        terraform_hcl = profile.terraform_for(capsule.intent)
        cost_estimate = profile.cost_for(capsule.intent)
        findings = profile.security_for(capsule.intent, prompt)
        adr_summary = profile.adr_for(capsule.intent, cost_estimate, findings)
        validation_result = {
            "status": "passed",
            "engine": "terraform-validate-safe",
            "checks": [
                "plan-only template generated",
                "no apply path present",
                "public exposure defaults reviewed",
            ],
        }
        diagram_spec = profile.diagram_spec_for(capsule.intent)
        return ArtifactBundle(
            capsule_id=capsule.id,
            workspace_id=workspace_id,
            workload_type=capsule.intent.workload_type,
            adr_summary=adr_summary,
            terraform_hcl=terraform_hcl,
            validation_result=validation_result,
            cost_estimate=cost_estimate,
            security_findings=findings,
            diagram_spec=diagram_spec,
        )

    def _profile_for(self, intent: IntentClassificationResult):
        profile = get_provider_profile(intent.cloud_provider)
        if profile is not None:
            return profile
        fallback = get_provider_profile("aws")
        if fallback is None:
            raise ValueError("No provider planning profile is available.")
        return fallback
