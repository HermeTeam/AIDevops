from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any

from smart_mcp_control_plane.domain.models import (
    ApprovalRequest,
    ArtifactBundle,
    AuditEvent,
    AuditEventType,
    BillingSummary,
    CloudAccount,
    HiddenTool,
    IntentClassificationResult,
    McpServer,
    PolicyDecisionType,
    Tool,
    ToolCapsule,
    ToolCapsuleSource,
    ToolOutput,
)
from smart_mcp_control_plane.services.artifact_generator import ArtifactGenerator
from smart_mcp_control_plane.services.errors import bad_request, forbidden, not_found
from smart_mcp_control_plane.services.intent_classifier import IntentClassifier
from smart_mcp_control_plane.services.router import SmartToolRouter
from smart_mcp_control_plane.services.server_manager import ServerManager
from smart_mcp_control_plane.services.store import InMemoryStore

logger = logging.getLogger(__name__)


class ControlPlaneService:
    def __init__(
        self,
        *,
        store: InMemoryStore,
        intent_classifier: IntentClassifier,
        router: SmartToolRouter,
        artifact_generator: ArtifactGenerator,
        server_manager: ServerManager,
        capsule_ttl_minutes: int,
        default_workspace_id: str,
        default_user_id: str,
        default_agent_id: str,
        default_organization_id: str,
    ) -> None:
        self.store = store
        self.intent_classifier = intent_classifier
        self.router = router
        self.artifact_generator = artifact_generator
        self.server_manager = server_manager
        self.capsule_ttl_minutes = capsule_ttl_minutes
        self.default_workspace_id = default_workspace_id
        self.default_user_id = default_user_id
        self.default_agent_id = default_agent_id
        self.default_organization_id = default_organization_id

    def connect_cloud_account(self, provider: str, account_name: str, external_id: str | None) -> CloudAccount:
        account = CloudAccount(
            workspace_id=self.default_workspace_id,
            provider=provider,
            account_name=account_name,
            external_id=external_id,
        )
        self.store.cloud_accounts[account.id] = account
        self._audit(
            AuditEventType.cloud_account_connected,
            summary=f"Connected {provider} account {account.account_name} in read-only mode.",
            data={"cloudAccountId": account.id, "provider": provider, "status": account.status},
        )
        return account

    def connect_aws_account(self, account_name: str, external_id: str | None) -> CloudAccount:
        return self.connect_cloud_account("aws", account_name, external_id)

    def plan(self, prompt: str, session_id: str) -> tuple[ToolCapsule, ArtifactBundle]:
        if not prompt.strip():
            raise bad_request("empty_prompt", "Prompt must not be empty.")

        workspace = self.store.workspaces[self.default_workspace_id]
        if workspace.balance <= 0:
            raise forbidden("insufficient_balance", "Workspace is in restricted mode because balance is depleted.")

        self._audit(AuditEventType.request_received, summary="Received planning request.", data={"prompt": prompt, "sessionId": session_id})
        intent = self.intent_classifier.classify(prompt)
        self._audit(
            AuditEventType.intent_classified,
            summary=f"Classified request as {intent.intent} for {intent.workload_type}.",
            data=intent.model_dump(mode="json"),
        )

        selected_tools, hidden_tools = self.router.route(
            workspace=workspace,
            tools=list(self.store.tool_registry.values()),
            intent=intent.intent,
            workload_type=intent.workload_type,
            cloud_provider=intent.cloud_provider,
        )
        self._audit(
            AuditEventType.policy_evaluated,
            summary="Applied deterministic policy and routing filters.",
            data={
                "selectedToolIds": [tool.id for tool in selected_tools],
                "hiddenTools": [hidden.model_dump(mode="json") for hidden in hidden_tools],
            },
        )

        capsule = self.create_capsule_from_intent(
            session_id=session_id,
            prompt=prompt,
            intent=intent,
            selected_tools=selected_tools,
            hidden_tools=hidden_tools,
        )
        artifact = self.generate_artifact_for_capsule(capsule=capsule, prompt=prompt)
        return capsule, artifact

    def generate_artifact_for_capsule(self, *, capsule: ToolCapsule, prompt: str) -> ArtifactBundle:
        artifact = self.artifact_generator.generate(
            workspace_id=self.store.workspaces[self.default_workspace_id].id,
            capsule=capsule,
            prompt=prompt,
        )
        self.store.artifacts[artifact.id] = artifact
        self._audit(
            AuditEventType.artifact_created,
            summary="Generated plan-only artifact bundle.",
            capsule_id=capsule.id,
            artifact_id=artifact.id,
            data={"workloadType": artifact.workload_type, "validationStatus": artifact.validation_result["status"]},
        )
        return artifact

    def list_tools(self, capsule_id: str) -> list[Tool]:
        capsule = self._require_capsule(capsule_id)
        return [self.store.tool_registry[tool_id] for tool_id in capsule.selected_tool_ids]

    @staticmethod
    def _compact_name(name: str) -> str:
        """Strip all non-alphanumeric characters and lowercase for fuzzy matching."""
        return re.sub(r"[^a-z0-9]", "", name.lower())

    def call_tool(self, capsule_id: str, tool_name: str, arguments: dict[str, Any]) -> ToolOutput:
        capsule = self._require_capsule(capsule_id)
        capsule_tools = self.list_tools(capsule_id)

        # Exact match first
        tool = next((t for t in capsule_tools if t.name == tool_name), None)

        # Fallback: compacted name matching (handles dot-stripped names like
        # 'planninggenerate_architecture' → 'planning.generate_architecture')
        if tool is None:
            compact_requested = self._compact_name(tool_name)
            tool = next(
                (t for t in capsule_tools if self._compact_name(t.name) == compact_requested),
                None,
            )
            if tool is not None:
                logger.info(
                    "Resolved compacted tool name: requested=%s compact=%s matched=%s capsule_id=%s",
                    tool_name,
                    compact_requested,
                    tool.name,
                    capsule_id,
                )

        if tool is None:
            # Check hidden tools with both exact and compacted matching
            compact_requested = self._compact_name(tool_name)
            if any(
                hidden.name == tool_name or self._compact_name(hidden.name) == compact_requested
                for hidden in capsule.hidden_tools
            ):
                raise forbidden("hidden_tool", "Tool is hidden by policy for this capsule.")
            raise not_found("tool_not_in_capsule", "Tool is not available in the active Tool Capsule.")

        if self.store.workspaces[self.default_workspace_id].balance <= 0:
            raise forbidden("insufficient_balance", "Tool call blocked by restricted billing mode.")

        tool_output = self._execute_tool(tool, capsule, arguments)
        audit_event = self._audit(
            AuditEventType.tool_called,
            summary=f"Executed tool {tool.name} through MCP gateway.",
            capsule_id=capsule.id,
            data={"toolName": tool.name, "arguments": arguments},
        )
        tool_output.audit_event_id = audit_event.id
        return tool_output

    def get_capsule(self, capsule_id: str) -> ToolCapsule:
        return self._require_capsule(capsule_id)

    def get_artifact(self, artifact_id: str) -> ArtifactBundle:
        artifact = self.store.artifacts.get(artifact_id)
        if artifact is None:
            raise not_found("artifact_not_found", "Artifact bundle was not found.")
        return artifact

    def list_audit_events(self) -> list[AuditEvent]:
        return sorted(self.store.audit_events.values(), key=lambda event: event.created_at)

    def get_billing_summary(self) -> BillingSummary:
        workspace = self.store.workspaces[self.default_workspace_id]
        return BillingSummary(
            workspace_id=workspace.id,
            balance=workspace.balance,
            restricted_mode=workspace.balance <= 0,
        )

    def create_approval_request(self, capsule_id: str, artifact_id: str | None, policy_reason: str) -> ApprovalRequest:
        capsule = self._require_capsule(capsule_id)
        security_summary = None
        cost_summary = None
        if artifact_id is not None:
            artifact = self.get_artifact(artifact_id)
            security_summary = "; ".join(finding.summary for finding in artifact.security_findings)
            cost_summary = f"${artifact.cost_estimate.monthly_estimate_low:.0f}-${artifact.cost_estimate.monthly_estimate_high:.0f}/month"
        approval = ApprovalRequest(
            workspace_id=self.default_workspace_id,
            requester_user_id=self.default_user_id,
            agent_id=self.default_agent_id,
            capsule_id=capsule.id,
            artifact_id=artifact_id,
            policy_reason=policy_reason,
            cost_impact_summary=cost_summary,
            security_summary=security_summary,
        )
        self.store.approvals[approval.id] = approval
        self._audit(
            AuditEventType.approval_requested,
            summary="Created governance-only approval request.",
            capsule_id=capsule.id,
            artifact_id=artifact_id,
            data={"approvalId": approval.id, "policyReason": policy_reason},
        )
        return approval

    def create_capsule_from_intent(
        self,
        *,
        session_id: str,
        prompt: str,
        intent: IntentClassificationResult,
        selected_tools: list[Tool],
        hidden_tools: list[HiddenTool],
        replacement_of: str | None = None,
        update_reason: str = "initial",
        source: ToolCapsuleSource = ToolCapsuleSource.rule_based,
        provider_catalog_hash: str | None = None,
        provider_capabilities_snapshot: dict[str, Any] | None = None,
    ) -> ToolCapsule:
        fingerprint = sha256(
            f"{prompt}|{intent.intent}|{intent.workload_type}|{intent.cloud_provider}|{self.default_workspace_id}|{provider_catalog_hash or ''}".encode()
        ).hexdigest()
        previous = self.store.capsules.get(replacement_of) if replacement_of else None
        capsule = ToolCapsule(
            version=(previous.version + 1) if previous else 1,
            organization_id=self.default_organization_id,
            workspace_id=self.default_workspace_id,
            user_id=self.default_user_id,
            agent_id=self.default_agent_id,
            session_id=session_id,
            context_fingerprint=fingerprint,
            selected_tool_ids=[tool.id for tool in selected_tools],
            hidden_tools=hidden_tools,
            policy_mode=self.store.workspaces[self.default_workspace_id].policy_mode,
            risk_boundaries=["no_direct_apply", "dangerous_tools_hidden", "audit_required"],
            intent=intent,
            provider_catalog_hash=provider_catalog_hash,
            provider_capabilities_snapshot=provider_capabilities_snapshot or {},
            expires_at=datetime.now(UTC) + timedelta(minutes=self.capsule_ttl_minutes),
            replacement_of=replacement_of,
            update_reason=update_reason,
            source=source,
        )
        self.store.capsules[capsule.id] = capsule
        self._audit(
            AuditEventType.capsule_created,
            summary="Created Tool Capsule for active planning session.",
            capsule_id=capsule.id,
            data={
                "selectedToolIds": capsule.selected_tool_ids,
                "hiddenToolCount": len(hidden_tools),
                "source": capsule.source.value,
                "replacementOf": replacement_of,
            },
        )
        return capsule

    def record_audit(
        self,
        event_type: AuditEventType,
        *,
        summary: str,
        data: dict[str, Any],
        capsule_id: str | None = None,
        artifact_id: str | None = None,
        reason_code: str | None = None,
    ) -> AuditEvent:
        return self._audit(
            event_type,
            summary=summary,
            data=data,
            capsule_id=capsule_id,
            artifact_id=artifact_id,
            reason_code=reason_code,
        )

    def _require_capsule(self, capsule_id: str) -> ToolCapsule:
        capsule = self.store.capsules.get(capsule_id)
        if capsule is None:
            raise not_found("capsule_not_found", "Tool Capsule was not found.")
        if capsule.expires_at <= datetime.now(UTC):
            raise forbidden("expired_capsule", "Tool Capsule has expired and must be recreated.")
        return capsule

    def _audit(
        self,
        event_type: AuditEventType,
        *,
        summary: str,
        data: dict[str, Any],
        capsule_id: str | None = None,
        artifact_id: str | None = None,
        reason_code: str | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            event_type=event_type,
            organization_id=self.default_organization_id,
            workspace_id=self.default_workspace_id,
            user_id=self.default_user_id,
            agent_id=self.default_agent_id,
            capsule_id=capsule_id,
            artifact_id=artifact_id,
            summary=summary,
            reason_code=reason_code,
            data=data,
        )
        self.store.audit_events[event.id] = event
        return event

    def _execute_tool(self, tool: Tool, capsule: ToolCapsule, arguments: dict[str, Any]) -> ToolOutput:
        artifact = next(
            (item for item in self.store.artifacts.values() if item.capsule_id == capsule.id),
            None,
        )

        if tool.name == "planning.generate_architecture":
            summary = artifact.adr_summary if artifact else "Architecture summary unavailable."
            logger.info(
                "Executing planning.generate_architecture: capsule_id=%s artifact_found=%s workload_type=%s risk_mode=%s summary_source=%s",
                capsule.id,
                artifact is not None,
                capsule.intent.workload_type,
                capsule.intent.risk_mode.value,
                "artifact" if artifact is not None else "placeholder_unavailable",
            )
            return ToolOutput(
                status="ok",
                summary=summary,
                data={"workloadType": capsule.intent.workload_type, "riskMode": capsule.intent.risk_mode},
                evidence=["Tool Capsule risk boundary: no_direct_apply"],
                policy_decision=PolicyDecisionType.allowed,
                audit_event_id="pending",
            )

        if tool.name == "aws.read_inventory":
            account_count = len(self.store.cloud_accounts)
            return ToolOutput(
                status="ok",
                summary=f"Discovered {account_count} connected AWS account(s) in read-only mode.",
                data={"connectedAccounts": account_count, "mode": "read_only"},
                evidence=["AWS connector is onboarding-only in this MVP slice."],
                warnings=["Discovery is a synthetic summary until a live AWS connector is attached."],
                policy_decision=PolicyDecisionType.allowed,
                audit_event_id="pending",
            )

        if tool.name == "iac.generate_terraform":
            if artifact is None:
                raise not_found("artifact_missing", "Terraform artifact is not available for this capsule.")
            return ToolOutput(
                status="ok",
                summary="Generated plan-only Terraform artifact.",
                data={"terraform": artifact.terraform_hcl, "validation": artifact.validation_result},
                evidence=["terraform validate equivalent checks passed"],
                warnings=["No apply path is available in MVP."],
                policy_decision=PolicyDecisionType.allowed,
                audit_event_id="pending",
            )

        if tool.name == "cost.estimate_monthly":
            if artifact is None:
                raise not_found("artifact_missing", "Cost artifact is not available for this capsule.")
            return ToolOutput(
                status="ok",
                summary="Generated monthly cost estimate.",
                data=artifact.cost_estimate.model_dump(mode="json"),
                evidence=artifact.cost_estimate.assumptions,
                warnings=["Estimate only; not an invoice or provider guarantee."],
                policy_decision=PolicyDecisionType.allowed,
                audit_event_id="pending",
            )

        if tool.name == "security.review_plan":
            if artifact is None:
                raise not_found("artifact_missing", "Security artifact is not available for this capsule.")
            return ToolOutput(
                status="ok",
                summary=f"Produced {len(artifact.security_findings)} security finding(s).",
                data={"findings": [finding.model_dump(mode="json") for finding in artifact.security_findings]},
                evidence=[finding.evidence for finding in artifact.security_findings],
                warnings=["Compliance automation is outside MVP scope."],
                policy_decision=PolicyDecisionType.allowed,
                audit_event_id="pending",
            )

        if tool.name == "governance.create_approval":
            approval = self.create_approval_request(
                capsule_id=capsule.id,
                artifact_id=arguments.get("artifactId"),
                policy_reason=arguments.get("policyReason", "manual_review_requested"),
            )
            return ToolOutput(
                status="ok",
                summary="Created governance-only approval request.",
                data=approval.model_dump(mode="json"),
                evidence=["Approval does not grant direct cloud execution in MVP."],
                warnings=["This approval acts as review/governance state only."],
                policy_decision=PolicyDecisionType.allowed,
                audit_event_id="pending",
            )

        server = self._find_server_for_tool(tool.id)
        if server is not None:
            return self.server_manager.call_tool(server, tool.name, arguments, capsule)

        raise not_found("tool_implementation_missing", f"No implementation found for tool {tool.name}.")

    def _find_server_for_tool(self, tool_id: str) -> McpServer | None:
        for server in self.store.mcp_servers.values():
            if tool_id in server.discovered_tool_ids:
                return server
        return None
