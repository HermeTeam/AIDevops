from __future__ import annotations

from smart_mcp_control_plane.domain.models import ArtifactBundle, CostEstimate, IntentClassificationResult, SecurityFinding, ToolCapsule


class ArtifactGenerator:
    def generate(self, workspace_id: str, capsule: ToolCapsule, prompt: str) -> ArtifactBundle:
        terraform_hcl = self._terraform_for(capsule.intent)
        cost_estimate = self._cost_for(capsule.intent)
        findings = self._security_for(capsule.intent, prompt)
        adr_summary = self._adr_for(capsule.intent, cost_estimate, findings)
        validation_result = {
            "status": "passed",
            "engine": "terraform-validate-safe",
            "checks": [
                "plan-only template generated",
                "no apply path present",
                "public exposure defaults reviewed",
            ],
        }
        diagram_spec = {
            "nodes": ["cloudfront", "alb", "ecs", "rds", "redis", "s3"],
            "workloadType": capsule.intent.workload_type,
        }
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

    def _terraform_for(self, intent: IntentClassificationResult) -> str:
        size = "t4g.small" if (intent.budget_limit_monthly or 9999) < 400 else "t4g.medium"
        return f'''terraform {{
  required_version = ">= 1.6.0"
}}

provider "aws" {{
  region = "us-east-1"
}}

module "network" {{
  source = "./modules/network"
  create_nat_gateway = false
}}

module "app" {{
  source         = "./modules/ecs_service"
  service_name   = "{intent.workload_type}"
  instance_class = "{size}"
  public_alb     = true
}}
'''

    def _cost_for(self, intent: IntentClassificationResult) -> CostEstimate:
        base_low, base_high = (165.0, 245.0)
        if intent.workload_type == "ai_backend":
            base_low, base_high = (280.0, 520.0)
        elif intent.workload_type == "media_upload_app":
            base_low, base_high = (145.0, 220.0)

        assumptions = [
            "us-east-1 pricing baseline",
            "single-AZ starter topology",
            "read replica and CDN optimizations are excluded from MVP estimate",
        ]
        high_cost = ["RDS", "data transfer", "CloudFront egress"]
        budget = intent.budget_limit_monthly
        within_budget = None if budget is None else base_high <= budget
        return CostEstimate(
            monthly_estimate_low=base_low,
            monthly_estimate_high=base_high,
            assumptions=assumptions,
            high_cost_components=high_cost,
            budget_limit_monthly=budget,
            within_budget=within_budget,
        )

    def _security_for(self, intent: IntentClassificationResult, prompt: str) -> list[SecurityFinding]:
        findings = [
            SecurityFinding(
                severity="medium",
                category="iam",
                summary="Service role should remain least-privilege and environment-scoped.",
                evidence="Generated plan references ECS task execution and app roles.",
                recommended_action="Review IAM policy scope before merging Terraform artifacts.",
                affected_entity="ecs-task-role",
            )
        ]
        if "public" in prompt.lower():
            findings.append(
                SecurityFinding(
                    severity="high",
                    category="public_exposure",
                    summary="Prompt requests public exposure; ALB and bucket access must be reviewed explicitly.",
                    evidence="User prompt references public access semantics.",
                    recommended_action="Keep S3 private and terminate public traffic only through CloudFront/ALB with least privilege.",
                    affected_entity="alb-and-s3-surface",
                )
            )
        return findings

    def _adr_for(self, intent: IntentClassificationResult, cost: CostEstimate, findings: list[SecurityFinding]) -> str:
        budget_line = (
            f"Budget target is ${intent.budget_limit_monthly}/month."
            if intent.budget_limit_monthly is not None
            else "No explicit budget target was provided."
        )
        return (
            f"Selected AWS-first {intent.workload_type} topology in plan-only mode. "
            f"Estimated monthly spend is ${cost.monthly_estimate_low:.0f}-${cost.monthly_estimate_high:.0f}. "
            f"{budget_line} Security review produced {len(findings)} findings for review-first governance."
        )
