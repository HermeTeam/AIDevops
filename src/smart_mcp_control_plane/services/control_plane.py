from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.domain.models import (
    ApprovalRequest,
    ArtifactBundle,
    AuditEvent,
    AuditEventType,
    BillingSummary,
    CloudAccount,
    CloudAccountStatus,
    GatedTool,
    HiddenTool,
    IntentClassificationResult,
    McpServer,
    PolicyDecision,
    PolicyDecisionType,
    Tool,
    ToolCapsule,
    ToolCapsuleSource,
    ToolOutput,
)
from smart_mcp_control_plane.services.artifact_generator import ArtifactGenerator
from smart_mcp_control_plane.services.aws_onboarding import AwsOnboardingService
from smart_mcp_control_plane.services.errors import bad_request, forbidden, not_found
from smart_mcp_control_plane.services.intent_classifier import IntentClassifier
from smart_mcp_control_plane.services.router import SmartToolRouter
from smart_mcp_control_plane.services.server_manager import ServerManager
from smart_mcp_control_plane.services.store import InMemoryStore
from smart_mcp_control_plane.services.tool_confirmation import CONFIRMATION_ARGUMENT_KEY, ToolConfirmationService, strip_confirmation_metadata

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
        aws_onboarding: AwsOnboardingService | None = None,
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
        self.aws_onboarding = aws_onboarding or AwsOnboardingService()
        self.capsule_ttl_minutes = capsule_ttl_minutes
        self.default_workspace_id = default_workspace_id
        self.default_user_id = default_user_id
        self.default_agent_id = default_agent_id
        self.default_organization_id = default_organization_id
        self.tool_confirmation_service = ToolConfirmationService(
            store=store,
            default_organization_id=default_organization_id,
            default_workspace_id=default_workspace_id,
            default_user_id=default_user_id,
            default_agent_id=default_agent_id,
            ttl_minutes=settings.tool_confirmation_ttl_minutes,
        )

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

    def onboard_aws_via_assume_role(
        self,
        account_name: str,
        role_arn: str,
        external_id: str,
        region: str,
        session_name: str | None = None,
    ) -> CloudAccount:
        """Onboard an AWS account via STS AssumeRole with External ID."""
        account = self.aws_onboarding.onboard_via_assume_role(
            role_arn=role_arn,
            external_id=external_id,
            region=region,
            account_name=account_name,
            session_name=session_name,
        )
        account.workspace_id = self.default_workspace_id
        self.store.cloud_accounts[account.id] = account
        self._audit(
            AuditEventType.cloud_account_connected,
            summary=f"Onboarded AWS account {account.account_name} via AssumeRole in read-only mode.",
            data={
                "cloudAccountId": account.id,
                "provider": "aws",
                "status": account.status,
                "roleArn": account.role_arn,
                "region": account.region,
                "credentialsExpireAt": account.credentials_expire_at.isoformat() if account.credentials_expire_at else None,
            },
        )
        self._audit(
            AuditEventType.aws_session_obtained,
            summary=f"Obtained temporary read-only session for AWS account {account.account_name}.",
            data={
                "cloudAccountId": account.id,
                "accountId": account.account_id,
                "region": account.region,
                "expiresAt": account.credentials_expire_at.isoformat() if account.credentials_expire_at else None,
            },
        )
        return account

    def get_cloud_account(self, account_id: str) -> CloudAccount:
        """Retrieve a cloud account by ID."""
        account = self.store.cloud_accounts.get(account_id)
        if account is None:
            raise not_found("cloud_account_not_found", f"Cloud account '{account_id}' not found.")
        return account

    def check_cloud_account_health(self, account_id: str) -> dict[str, Any]:
        """Check the health of a cloud account connection."""
        account = self.get_cloud_account(account_id)
        health = self.aws_onboarding.check_health(account)
        account.last_health_check_at = datetime.now(UTC)
        if account.is_credentials_expired and account.status == CloudAccountStatus.connected_read_only.value:
            account.status = CloudAccountStatus.expired.value
            self._audit(
                AuditEventType.aws_session_expired,
                summary=f"AWS session expired for account {account.account_name}.",
                data={"cloudAccountId": account.id, "accountId": account.account_id},
            )
        self.store.cloud_accounts[account.id] = account
        self._audit(
            AuditEventType.aws_connection_health_check,
            summary=f"Health check for AWS account {account.account_name}: reachable={health.get('reachable')}.",
            data={"cloudAccountId": account.id, "health": health},
        )
        return health

    def disconnect_cloud_account(self, account_id: str) -> CloudAccount:
        """Disconnect a cloud account and discard cached credentials."""
        account = self.get_cloud_account(account_id)
        account = self.aws_onboarding.disconnect(account)
        self.store.cloud_accounts[account.id] = account
        self._audit(
            AuditEventType.aws_account_disconnected,
            summary=f"Disconnected AWS account {account.account_name}.",
            data={"cloudAccountId": account.id, "provider": account.provider},
        )
        return account

    def reconnect_cloud_account(self, account_id: str) -> CloudAccount:
        """Reconnect a previously disconnected cloud account."""
        account = self.get_cloud_account(account_id)
        account = self.aws_onboarding.reconnect(account)
        self.store.cloud_accounts[account.id] = account
        self._audit(
            AuditEventType.aws_account_reconnected,
            summary=f"Reconnected AWS account {account.account_name} via AssumeRole.",
            data={
                "cloudAccountId": account.id,
                "credentialsExpireAt": account.credentials_expire_at.isoformat() if account.credentials_expire_at else None,
            },
        )
        self._audit(
            AuditEventType.aws_session_obtained,
            summary=f"Obtained new temporary read-only session for AWS account {account.account_name} after reconnect.",
            data={
                "cloudAccountId": account.id,
                "accountId": account.account_id,
                "region": account.region,
                "expiresAt": account.credentials_expire_at.isoformat() if account.credentials_expire_at else None,
            },
        )
        return account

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

        selected_tools, gated_tools, hidden_tools = self.router.route(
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
                "gatedTools": [gated.model_dump(mode="json") for gated in gated_tools],
                "hiddenTools": [hidden.model_dump(mode="json") for hidden in hidden_tools],
            },
        )

        capsule = self.create_capsule_from_intent(
            session_id=session_id,
            prompt=prompt,
            intent=intent,
            selected_tools=selected_tools,
            gated_tools=gated_tools,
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
        tool_ids = [*capsule.selected_tool_ids, *(gated.tool_id for gated in capsule.gated_tools)]
        return [self.store.tool_registry[tool_id] for tool_id in tool_ids if tool_id in self.store.tool_registry]

    @staticmethod
    def _compact_name(name: str) -> str:
        return re.sub(r"[^a-z0-9]", "", name.lower())

    def _resolve_tool_for_call(self, capsule: ToolCapsule, tool_name: str) -> Tool | None:
        tool_ids = [*capsule.selected_tool_ids, *(gated.tool_id for gated in capsule.gated_tools)]
        capsule_tools = [self.store.tool_registry[tool_id] for tool_id in tool_ids if tool_id in self.store.tool_registry]

        tool = next((t for t in capsule_tools if t.name == tool_name), None)
        if tool is not None:
            return tool

        compact_requested = self._compact_name(tool_name)
        matches = [t for t in capsule_tools if self._compact_name(t.name) == compact_requested]
        if len(matches) > 1:
            raise bad_request("ambiguous_tool_name", "Tool name matches more than one Tool Capsule entry.")
        if matches:
            logger.info(
                "Resolved compacted tool name: requested=%s compact=%s matched=%s capsule_id=%s",
                tool_name,
                compact_requested,
                matches[0].name,
                capsule.id,
            )
            return matches[0]
        return None

    @staticmethod
    def _redact_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
        redacted: dict[str, Any] = {}
        for key, value in arguments.items():
            key_lower = key.lower()
            if any(token in key_lower for token in ("secret", "token", "password", "key", "credential")):
                redacted[key] = "[REDACTED]"
            else:
                redacted[key] = value
        return redacted

    def _confirmation_required_output(
        self,
        *,
        capsule: ToolCapsule,
        tool: Tool,
        decision: PolicyDecision,
        arguments: dict[str, Any],
    ) -> ToolOutput:
        confirmation = self.tool_confirmation_service.create_request(
            capsule=capsule,
            tool=tool,
            decision=decision,
            arguments=arguments,
        )
        audit_event = self._audit(
            AuditEventType.tool_confirmation_requested,
            summary=f"Requested explicit confirmation for tool {tool.name}.",
            capsule_id=capsule.id,
            data={
                "confirmationId": confirmation.id,
                "toolName": tool.name,
                "argumentsHash": confirmation.arguments_hash,
                "riskLevel": confirmation.risk_level.value,
            },
            reason_code=decision.reason_code,
        )
        return ToolOutput(
            status="confirmation_required",
            summary="Tool call requires explicit confirmation before execution.",
            data={
                "confirmationId": confirmation.id,
                "toolName": tool.name,
                "riskLevel": confirmation.risk_level.value,
                "argumentsHash": confirmation.arguments_hash,
                "expiresAt": confirmation.expires_at.isoformat(),
                "preview": confirmation.preview,
                "nextTool": "smartmcp.confirm_tool_call",
                "confirmationArgumentKey": CONFIRMATION_ARGUMENT_KEY,
            },
            evidence=["Dangerous tool calls are never executed without matching confirmation."],
            warnings=[decision.human_reason],
            policy_decision=PolicyDecisionType.confirmation_required,
            audit_event_id=audit_event.id,
        )

    def _approval_required_output(
        self,
        *,
        capsule: ToolCapsule,
        tool: Tool,
        decision: PolicyDecision,
        arguments: dict[str, Any],
    ) -> ToolOutput:
        audit_event = self._audit(
            AuditEventType.tool_execution_blocked,
            summary=f"Tool {tool.name} requires approval before execution.",
            capsule_id=capsule.id,
            data={"toolName": tool.name, "arguments": self._redact_arguments(arguments), "reasonCode": decision.reason_code},
            reason_code=decision.reason_code,
        )
        return ToolOutput(
            status="approval_required",
            summary="Tool call requires governance approval before execution.",
            data={
                "toolName": tool.name,
                "riskLevel": decision.risk_level.value,
                "reasonCode": decision.reason_code,
                "approvalScope": "exact_tool_call",
            },
            evidence=["High-risk tool calls require approval and then explicit confirmation."],
            warnings=[decision.human_reason],
            policy_decision=PolicyDecisionType.approval_required,
            audit_event_id=audit_event.id,
        )

    def call_tool(self, capsule_id: str, tool_name: str, arguments: dict[str, Any]) -> ToolOutput:
        capsule = self._require_capsule(capsule_id)
        tool = self._resolve_tool_for_call(capsule, tool_name)
        if tool is None:
            compact_requested = self._compact_name(tool_name)
            if any(
                hidden.name == tool_name or self._compact_name(hidden.name) == compact_requested
                for hidden in capsule.hidden_tools
            ):
                raise forbidden("hidden_tool", "Tool is hidden by policy for this capsule.")
            raise not_found("tool_not_in_capsule", "Tool is not available in the active Tool Capsule.")

        if self.store.workspaces[self.default_workspace_id].balance <= 0:
            raise forbidden("insufficient_balance", "Tool call blocked by restricted billing mode.")

        clean_arguments, confirmation_id = strip_confirmation_metadata(arguments)
        workspace = self.store.workspaces[self.default_workspace_id]
        decision = self.router.policy_engine.evaluate(workspace, tool)
        if decision.decision == PolicyDecisionType.hidden:
            self._audit(
                AuditEventType.tool_execution_blocked,
                summary=f"Blocked hidden tool {tool.name} before execution.",
                capsule_id=capsule.id,
                data={"toolName": tool.name, "reasonCode": decision.reason_code},
                reason_code=decision.reason_code,
            )
            raise forbidden("hidden_tool", "Tool is hidden by policy for this capsule.")
        if decision.decision == PolicyDecisionType.blocked:
            self._audit(
                AuditEventType.tool_execution_blocked,
                summary=f"Blocked tool {tool.name} before execution.",
                capsule_id=capsule.id,
                data={"toolName": tool.name, "reasonCode": decision.reason_code},
                reason_code=decision.reason_code,
            )
            raise forbidden(decision.reason_code, decision.human_reason)
        if decision.decision == PolicyDecisionType.approval_required:
            return self._approval_required_output(capsule=capsule, tool=tool, decision=decision, arguments=clean_arguments)
        if decision.decision == PolicyDecisionType.confirmation_required:
            if confirmation_id is None:
                return self._confirmation_required_output(capsule=capsule, tool=tool, decision=decision, arguments=clean_arguments)
            confirmation = self.tool_confirmation_service.validate_for_execution(
                confirmation_id=confirmation_id,
                capsule=capsule,
                tool=tool,
                arguments=clean_arguments,
            )
            self.tool_confirmation_service.mark_used(confirmation.id)
            self._audit(
                AuditEventType.tool_confirmation_used,
                summary="Consumed one-time tool confirmation before execution.",
                capsule_id=capsule.id,
                data={"confirmationId": confirmation.id, "toolName": tool.name},
            )

        self._audit(
            AuditEventType.tool_execution_started,
            summary=f"Starting tool {tool.name} through MCP gateway.",
            capsule_id=capsule.id,
            data={"toolName": tool.name, "arguments": self._redact_arguments(clean_arguments)},
        )
        tool_output = self._execute_tool(tool, capsule, clean_arguments)
        audit_event = self._audit(
            AuditEventType.tool_execution_completed,
            summary=f"Executed tool {tool.name} through MCP gateway.",
            capsule_id=capsule.id,
            data={"toolName": tool.name, "arguments": self._redact_arguments(clean_arguments)},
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
        gated_tools: list[GatedTool] | None = None,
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
            gated_tools=gated_tools or [],
            hidden_tools=hidden_tools,
            policy_mode=self.store.workspaces[self.default_workspace_id].policy_mode,
            risk_boundaries=["dangerous_tools_gated", "explicit_confirmation_required", "audit_required"],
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
                "gatedToolCount": len(capsule.gated_tools),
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
