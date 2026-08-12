from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.domain.cost_analysis import CostSpikeAnalysisRequest
from smart_mcp_control_plane.domain.models import (
    ApprovalRequest, ArtifactBundle, AuditEvent, AuditEventType, BillingSummary,
    CloudAccount, GatedTool, HiddenTool, IntentClassificationResult, McpServer,
    PolicyDecision, PolicyDecisionType, Tool, ToolCapsule, ToolCapsuleSource, ToolOutput,
)
from smart_mcp_control_plane.services.artifact_generator import ArtifactGenerator
from smart_mcp_control_plane.services.cost_spike_analyzer import CostSpikeAnalyzer
from smart_mcp_control_plane.services.errors import ServiceError, bad_request, forbidden, not_found
from smart_mcp_control_plane.services.intent_classifier import IntentClassifier
from smart_mcp_control_plane.services.router import SmartToolRouter
from smart_mcp_control_plane.services.server_manager import ServerManager
from smart_mcp_control_plane.services.store import InMemoryStore
from smart_mcp_control_plane.services.tool_confirmation import (
    CONFIRMATION_ARGUMENT_KEY, ToolConfirmationService, strip_confirmation_metadata,
)

logger = logging.getLogger(__name__)


class ControlPlaneService:
    def __init__(self, *, store, intent_classifier, router, artifact_generator,
                 server_manager, cost_spike_analyzer, capsule_ttl_minutes,
                 default_workspace_id, default_user_id, default_agent_id,
                 default_organization_id):
        self.store = store
        self.intent_classifier = intent_classifier
        self.router = router
        self.artifact_generator = artifact_generator
        self.server_manager = server_manager
        self.cost_spike_analyzer = cost_spike_analyzer
        self.capsule_ttl_minutes = capsule_ttl_minutes
        self.default_workspace_id = default_workspace_id
        self.default_user_id = default_user_id
        self.default_agent_id = default_agent_id
        self.default_organization_id = default_organization_id
        self.tool_confirmation_service = ToolConfirmationService(
            store=store, default_organization_id=default_organization_id,
            default_workspace_id=default_workspace_id, default_user_id=default_user_id,
            default_agent_id=default_agent_id, ttl_minutes=settings.tool_confirmation_ttl_minutes)

    def connect_cloud_account(self, provider, account_name, external_id):
        account = CloudAccount(workspace_id=self.default_workspace_id, provider=provider,
                               account_name=account_name, external_id=external_id)
        self.store.cloud_accounts[account.id] = account
        self._audit(AuditEventType.cloud_account_connected,
                    summary=f"Connected {provider} account {account.account_name}.",
                    data={"cloudAccountId": account.id, "provider": provider, "status": account.status})
        return account

    def connect_aws_account(self, account_name, external_id):
        return self.connect_cloud_account("aws", account_name, external_id)

    def plan(self, prompt, session_id):
        if not prompt.strip():
            raise bad_request("empty_prompt", "Prompt must not be empty.")
        workspace = self.store.workspaces[self.default_workspace_id]
        if workspace.balance <= 0:
            raise forbidden("insufficient_balance", "Balance depleted.")
        self._audit(AuditEventType.request_received, summary="Received planning request.",
                    data={"prompt": prompt, "sessionId": session_id})
        intent = self.intent_classifier.classify(prompt)
        self._audit(AuditEventType.intent_classified,
                    summary=f"Classified as {intent.intent}/{intent.workload_type}.",
                    data=intent.model_dump(mode="json"))
        selected_tools, gated_tools, hidden_tools = self.router.route(
            workspace=workspace, tools=list(self.store.tool_registry.values()),
            intent=intent.intent, workload_type=intent.workload_type, cloud_provider=intent.cloud_provider)
        capsule = self.create_capsule_from_intent(
            session_id=session_id, prompt=prompt, intent=intent,
            selected_tools=selected_tools, gated_tools=gated_tools, hidden_tools=hidden_tools)
        artifact = self.generate_artifact_for_capsule(capsule=capsule, prompt=prompt)
        return capsule, artifact

    def generate_artifact_for_capsule(self, *, capsule, prompt):
        artifact = self.artifact_generator.generate(
            workspace_id=self.store.workspaces[self.default_workspace_id].id,
            capsule=capsule, prompt=prompt)
        self.store.artifacts[artifact.id] = artifact
        self._audit(AuditEventType.artifact_created,
                    summary="Generated plan-only artifact.",
                    capsule_id=capsule.id, artifact_id=artifact.id,
                    data={"workloadType": artifact.workload_type,
                          "validationStatus": artifact.validation_result["status"]})
        return artifact

    def list_tools(self, capsule_id):
        capsule = self._require_capsule(capsule_id)
        tool_ids = [*capsule.selected_tool_ids, *(g.tool_id for g in capsule.gated_tools)]
        return [self.store.tool_registry[t] for t in tool_ids if t in self.store.tool_registry]

    @staticmethod
    def _compact_name(name):
        return re.sub(r"[^a-z0-9]", "", name.lower())

    def _resolve_tool_for_call(self, capsule, tool_name):
        tool_ids = [*capsule.selected_tool_ids, *(g.tool_id for g in capsule.gated_tools)]
        capsule_tools = [self.store.tool_registry[t] for t in tool_ids if t in self.store.tool_registry]
        tool = next((t for t in capsule_tools if t.name == tool_name), None)
        if tool is not None:
            return tool
        compact = self._compact_name(tool_name)
        matches = [t for t in capsule_tools if self._compact_name(t.name) == compact]
        if len(matches) > 1:
            raise bad_request("ambiguous_tool_name", "Ambigous tool name.")
        if matches:
            return matches[0]
        return None

    @staticmethod
    def _redact_arguments(arguments):
        return {k: ("[REDACTED]" if any(t in k.lower() for t in ("secret","token","password","key","credential")) else v)
                for k, v in arguments.items()}

    def _confirmation_required_output(self, *, capsule, tool, decision, arguments):
        confirmation = self.tool_confirmation_service.create_request(
            capsule=capsule, tool=tool, decision=decision, arguments=arguments)
        self._audit(AuditEventType.tool_confirmation_requested,
                    summary=f"Confirmation required: {tool.name}.",
                    capsule_id=capsule.id,
                    data={"confirmationId": confirmation.id, "toolName": tool.name,
                          "riskLevel": confirmation.risk_level.value},
                    reason_code=decision.reason_code)
        return ToolOutput(status="confirmation_required",
                          summary="Tool call requires confirmation.",
                          data={"confirmationId": confirmation.id, "toolName": tool.name,
                                "riskLevel": confirmation.risk_level.value,
                                "expiresAt": confirmation.expires_at.isoformat(),
                                "preview": confirmation.preview,
                                "nextTool": "smartmcp.confirm_tool_call",
                                "confirmationArgumentKey": CONFIRMATION_ARGUMENT_KEY},
                          evidence=["Dangerous tool calls never executed without confirmation."],
                          warnings=[decision.human_reason],
                          policy_decision=PolicyDecisionType.confirmation_required,
                          audit_event_id=confirmation.id)

    def _approval_required_output(self, *, capsule, tool, decision, arguments):
        self._audit(AuditEventType.tool_execution_blocked,
                    summary=f"Tool {tool.name} requires approval.",
                    capsule_id=capsule.id,
                    data={"toolName": tool.name, "arguments": self._redact_arguments(arguments),
                          "reasonCode": decision.reason_code},
                    reason_code=decision.reason_code)
        return ToolOutput(status="approval_required",
                          summary="Tool call requires governance approval.",
                          data={"toolName": tool.name, "riskLevel": decision.risk_level.value,
                                "reasonCode": decision.reason_code, "approvalScope": "exact_tool_call"},
                          evidence=["High-risk tools require approval."],
                          warnings=[decision.human_reason],
                          policy_decision=PolicyDecisionType.approval_required,
                          audit_event_id="pending")

    def call_tool(self, capsule_id, tool_name, arguments):
        capsule = self._require_capsule(capsule_id)
        tool = self._resolve_tool_for_call(capsule, tool_name)
        if tool is None:
            raise not_found("tool_not_in_capsule", "Tool not available in capsule.")
        if self.store.workspaces[self.default_workspace_id].balance <= 0:
            raise forbidden("insufficient_balance", "Restricted billing mode.")
        clean_arguments, confirmation_id = strip_confirmation_metadata(arguments)
        workspace = self.store.workspaces[self.default_workspace_id]
        decision = self.router.policy_engine.evaluate(workspace, tool)
        if decision.decision == PolicyDecisionType.hidden:
            raise forbidden("hidden_tool", "Tool hidden by policy.")
        if decision.decision == PolicyDecisionType.blocked:
            raise forbidden(decision.reason_code, decision.human_reason)
        if decision.decision == PolicyDecisionType.approval_required:
            return self._approval_required_output(capsule=capsule, tool=tool, decision=decision, arguments=clean_arguments)
        if decision.decision == PolicyDecisionType.confirmation_required:
            if confirmation_id is None:
                return self._confirmation_required_output(capsule=capsule, tool=tool, decision=decision, arguments=clean_arguments)
            confirmation = self.tool_confirmation_service.validate_for_execution(
                confirmation_id=confirmation_id, capsule=capsule, tool=tool, arguments=clean_arguments)
            self.tool_confirmation_service.mark_used(confirmation.id)
        self._audit(AuditEventType.tool_execution_started,
                    summary=f"Starting tool {tool.name}.",
                    capsule_id=capsule.id,
                    data={"toolName": tool.name, "arguments": self._redact_arguments(clean_arguments)})
        tool_output = self._execute_tool(tool, capsule, clean_arguments)
        self._audit(AuditEventType.tool_execution_completed,
                    summary=f"Executed tool {tool.name}.",
                    capsule_id=capsule.id,
                    data={"toolName": tool.name, "arguments": self._redact_arguments(clean_arguments)})
        return tool_output

    def get_capsule(self, capsule_id):
        return self._require_capsule(capsule_id)

    def get_artifact(self, artifact_id):
        artifact = self.store.artifacts.get(artifact_id)
        if artifact is None:
            raise not_found("artifact_not_found", "Artifact not found.")
        return artifact

    def list_audit_events(self):
        return sorted(self.store.audit_events.values(), key=lambda e: e.created_at)

    def get_billing_summary(self):
        w = self.store.workspaces[self.default_workspace_id]
        return BillingSummary(workspace_id=w.id, balance=w.balance, restricted_mode=w.balance <= 0)

    def create_approval_request(self, capsule_id, artifact_id, policy_reason):
        capsule = self._require_capsule(capsule_id)
        approval = ApprovalRequest(
            workspace_id=self.default_workspace_id,
            requester_user_id=self.default_user_id,
            agent_id=self.default_agent_id,
            capsule_id=capsule.id, artifact_id=artifact_id,
            policy_reason=policy_reason)
        self.store.approvals[approval.id] = approval
        self._audit(AuditEventType.approval_requested,
                    summary="Created approval request.",
                    capsule_id=capsule.id, artifact_id=artifact_id,
                    data={"approvalId": approval.id})
        return approval

    def create_capsule_from_intent(self, *, session_id, prompt, intent, selected_tools,
                                   hidden_tools, gated_tools=None, replacement_of=None,
                                   update_reason="initial", source=ToolCapsuleSource.rule_based,
                                   provider_catalog_hash=None, provider_capabilities_snapshot=None):
        fingerprint = sha256(
            f"{prompt}|{intent.intent}|{intent.workload_type}|{intent.cloud_provider}|"
            f"{self.default_workspace_id}|{provider_catalog_hash or ''}".encode()).hexdigest()
        previous = self.store.capsules.get(replacement_of) if replacement_of else None
        capsule = ToolCapsule(
            version=(previous.version + 1) if previous else 1,
            organization_id=self.default_organization_id,
            workspace_id=self.default_workspace_id,
            user_id=self.default_user_id, agent_id=self.default_agent_id,
            session_id=session_id, context_fingerprint=fingerprint,
            selected_tool_ids=[t.id for t in selected_tools],
            gated_tools=gated_tools or [], hidden_tools=hidden_tools,
            policy_mode=self.store.workspaces[self.default_workspace_id].policy_mode,
            risk_boundaries=["dangerous_tools_gated", "explicit_confirmation_required", "audit_required"],
            intent=intent, provider_catalog_hash=provider_catalog_hash,
            provider_capabilities_snapshot=provider_capabilities_snapshot or {},
            expires_at=datetime.now(UTC) + timedelta(minutes=self.capsule_ttl_minutes),
            replacement_of=replacement_of, update_reason=update_reason, source=source)
        self.store.capsules[capsule.id] = capsule
        return capsule

    def record_audit(self, event_type, *, summary, data, capsule_id=None, artifact_id=None, reason_code=None):
        return self._audit(event_type, summary=summary, data=data,
                           capsule_id=capsule_id, artifact_id=artifact_id, reason_code=reason_code)

    def _require_capsule(self, capsule_id):
        capsule = self.store.capsules.get(capsule_id)
        if capsule is None:
            raise not_found("capsule_not_found", "Capsule not found.")
        if capsule.expires_at <= datetime.now(UTC):
            raise forbidden("expired_capsule", "Capsule has expired.")
        return capsule

    def _audit(self, event_type, *, summary, data, capsule_id=None, artifact_id=None, reason_code=None):
        event = AuditEvent(event_type=event_type, organization_id=self.default_organization_id,
                           workspace_id=self.default_workspace_id, user_id=self.default_user_id,
                           agent_id=self.default_agent_id, capsule_id=capsule_id,
                           artifact_id=artifact_id, summary=summary, reason_code=reason_code, data=data)
        self.store.audit_events[event.id] = event
        return event

    def _execute_tool(self, tool, capsule, arguments):
        artifact = next((a for a in self.store.artifacts.values() if a.capsule_id == capsule.id), None)

        if tool.name == "planning.generate_architecture":
            summary = artifact.adr_summary if artifact else "Architecture summary unavailable."
            return ToolOutput(status="ok", summary=summary,
                              data={"workloadType": capsule.intent.workload_type, "riskMode": capsule.intent.risk_mode},
                              evidence=["Tool Capsule risk boundary: no_direct_apply"],
                              policy_decision=PolicyDecisionType.allowed, audit_event_id="pending")

        if tool.name == "aws.read_inventory":
            n = len(self.store.cloud_accounts)
            return ToolOutput(status="ok", summary=f"Discovered {n} AWS account(s).",
                              data={"connectedAccounts": n, "mode": "read_only"},
                              evidence=["AWS connector is onboarding-only."],
                              warnings=["Synthetic summary until live AWS connector is attached."],
                              policy_decision=PolicyDecisionType.allowed, audit_event_id="pending")

        if tool.name == "iac.generate_terraform":
            if artifact is None:
                raise not_found("artifact_missing", "Terraform artifact not available.")
            return ToolOutput(status="ok", summary="Generated plan-only Terraform artifact.",
                              data={"terraform": artifact.terraform_hcl, "validation": artifact.validation_result},
                              evidence=["terraform validate checks passed"],
                              warnings=["No apply path in MVP."],
                              policy_decision=PolicyDecisionType.allowed, audit_event_id="pending")

        if tool.name == "cost.estimate_monthly":
            if artifact is None:
                raise not_found("artifact_missing", "Cost artifact not available.")
            return ToolOutput(status="ok", summary="Monthly cost estimate.",
                              data=artifact.cost_estimate.model_dump(mode="json"),
                              evidence=artifact.cost_estimate.assumptions,
                              warnings=["Estimate only."],
                              policy_decision=PolicyDecisionType.allowed, audit_event_id="pending")

        if tool.name == "cost.analyze_spike":
            try:
                req = CostSpikeAnalysisRequest(
                    workspace_id=arguments.get("workspace_id", self.default_workspace_id),
                    current_period_key=arguments.get("current_period_key", "last_7_days"),
                    comparison_period_keys=arguments.get("comparison_period_keys", ["last_30_days", "last_90_days"]),
                    max_causes=arguments.get("max_causes", 5))
                result = self.cost_spike_analyzer.analyze(req)
                return ToolOutput(
                    status="ok",
                    summary=f"Cost spike analysis: ${result.total_delta:+.2f} delta. {len(result.top_causes)} cause(s).",
                    data=result.model_dump(mode="json"),
                    evidence=[c.claim for c in result.top_causes],
                    warnings=[f"Monthly impact: ${result.estimated_monthly_impact}"] if result.estimated_monthly_impact else [],
                    policy_decision=PolicyDecisionType.allowed, audit_event_id="pending")
            except (ValueError, TypeError) as exc:
                raise ServiceError("cost_analysis_failed", str(exc), 422) from exc

        if tool.name == "security.review_plan":
            if artifact is None:
                raise not_found("artifact_missing", "Security artifact not available.")
            return ToolOutput(status="ok",
                              summary=f"{len(artifact.security_findings)} security finding(s).",
                              data={"findings": [f.model_dump(mode="json") for f in artifact.security_findings]},
                              evidence=[f.evidence for f in artifact.security_findings],
                              warnings=["Compliance outside MVP scope."],
                              policy_decision=PolicyDecisionType.allowed, audit_event_id="pending")

        if tool.name == "governance.create_approval":
            approval = self.create_approval_request(
                capsule_id=capsule.id,
                artifact_id=arguments.get("artifactId"),
                policy_reason=arguments.get("policyReason", "manual_review_requested"))
            return ToolOutput(status="ok", summary="Created approval request.",
                              data=approval.model_dump(mode="json"),
                              evidence=["Approval does not grant cloud execution."],
                              warnings=["Review/governance state only."],
                              policy_decision=PolicyDecisionType.allowed, audit_event_id="pending")

        server = self._find_server_for_tool(tool.id)
        if server is not None:
            return self.server_manager.call_tool(server, tool.name, arguments, capsule)

        raise not_found("tool_implementation_missing", f"No implementation for {tool.name}.")

    def _find_server_for_tool(self, tool_id):
        for s in self.store.mcp_servers.values():
            if tool_id in s.discovered_tool_ids:
                return s
        return None
