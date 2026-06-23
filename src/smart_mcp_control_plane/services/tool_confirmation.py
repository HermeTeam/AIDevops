from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.domain.models import (
    AgentConfirmationPolicy,
    AuditEventType,
    ConfirmationActorType,
    PolicyDecision,
    PolicyDecisionType,
    Tool,
    ToolCapsule,
    ToolConfirmationRequest,
    ToolConfirmationStatus,
    ToolRiskLevel,
)
from smart_mcp_control_plane.services.errors import bad_request, forbidden, not_found
from smart_mcp_control_plane.services.store import InMemoryStore

CONFIRMATION_ARGUMENT_KEY = "_smartmcp_confirmation_id"

_RISK_ORDER = {
    ToolRiskLevel.l0: 0,
    ToolRiskLevel.l1: 1,
    ToolRiskLevel.l2: 2,
    ToolRiskLevel.l3: 3,
    ToolRiskLevel.l4: 4,
    ToolRiskLevel.l5: 5,
}


def strip_confirmation_metadata(arguments: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    clean = dict(arguments)
    confirmation_id = clean.pop(CONFIRMATION_ARGUMENT_KEY, None)
    return clean, confirmation_id if isinstance(confirmation_id, str) else None


def canonical_arguments_hash(arguments: dict[str, Any]) -> str:
    canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(canonical.encode("utf-8")).hexdigest()


class ToolConfirmationService:
    def __init__(
        self,
        *,
        store: InMemoryStore,
        default_organization_id: str,
        default_workspace_id: str,
        default_user_id: str,
        default_agent_id: str,
        ttl_minutes: int,
    ) -> None:
        self.store = store
        self.default_organization_id = default_organization_id
        self.default_workspace_id = default_workspace_id
        self.default_user_id = default_user_id
        self.default_agent_id = default_agent_id
        self.ttl_minutes = ttl_minutes

    def create_request(
        self,
        *,
        capsule: ToolCapsule,
        tool: Tool,
        decision: PolicyDecision,
        arguments: dict[str, Any],
    ) -> ToolConfirmationRequest:
        clean_arguments, _ = strip_confirmation_metadata(arguments)
        arguments_hash = canonical_arguments_hash(clean_arguments)
        existing = self._find_pending_request(
            capsule_id=capsule.id,
            tool_id=tool.id,
            arguments_hash=arguments_hash,
        )
        if existing is not None:
            return existing

        request = ToolConfirmationRequest(
            organization_id=self.default_organization_id,
            workspace_id=self.default_workspace_id,
            session_id=capsule.session_id,
            capsule_id=capsule.id,
            requester_user_id=self.default_user_id,
            requester_agent_id=self.default_agent_id,
            tool_id=tool.id,
            tool_name=tool.name,
            provider=tool.provider,
            risk_level=decision.risk_level,
            decision=decision.decision,
            reason_code=decision.reason_code,
            human_reason=decision.human_reason,
            arguments=clean_arguments,
            arguments_hash=arguments_hash,
            preview=self._preview(tool=tool, decision=decision, arguments_hash=arguments_hash),
            expires_at=datetime.now(UTC) + timedelta(minutes=self.ttl_minutes),
        )
        self.store.tool_confirmations[request.id] = request
        return request

    def confirm(
        self,
        *,
        confirmation_id: str,
        actor_type: ConfirmationActorType = ConfirmationActorType.user,
        actor_id: str | None = None,
    ) -> ToolConfirmationRequest:
        request = self._require_request(confirmation_id)
        self._expire_if_needed(request)
        if request.status != ToolConfirmationStatus.pending:
            raise forbidden("invalid_confirmation_state", "Confirmation request is not pending.")
        if actor_type == ConfirmationActorType.agent:
            self._validate_agent_confirmation(actor_id=actor_id, request=request)

        request.status = ToolConfirmationStatus.confirmed
        request.confirmer_type = actor_type
        request.confirmer_id = actor_id or (self.default_agent_id if actor_type == ConfirmationActorType.agent else self.default_user_id)
        request.confirmed_at = datetime.now(UTC)
        return request

    def reject(
        self,
        *,
        confirmation_id: str,
        actor_type: ConfirmationActorType = ConfirmationActorType.user,
        actor_id: str | None = None,
    ) -> ToolConfirmationRequest:
        request = self._require_request(confirmation_id)
        self._expire_if_needed(request)
        if request.status != ToolConfirmationStatus.pending:
            raise forbidden("invalid_confirmation_state", "Confirmation request is not pending.")
        request.status = ToolConfirmationStatus.rejected
        request.confirmer_type = actor_type
        request.confirmer_id = actor_id or (self.default_agent_id if actor_type == ConfirmationActorType.agent else self.default_user_id)
        request.confirmed_at = datetime.now(UTC)
        return request

    def validate_for_execution(self, *, confirmation_id: str, capsule: ToolCapsule, tool: Tool, arguments: dict[str, Any]) -> ToolConfirmationRequest:
        request = self._require_request(confirmation_id)
        self._expire_if_needed(request)
        if request.status != ToolConfirmationStatus.confirmed:
            raise forbidden("confirmation_not_confirmed", "Tool call confirmation has not been confirmed.")
        if request.capsule_id != capsule.id or request.session_id != capsule.session_id or request.tool_id != tool.id:
            raise forbidden("confirmation_scope_mismatch", "Tool call confirmation does not match this capsule or tool.")
        arguments_hash = canonical_arguments_hash(arguments)
        if request.arguments_hash != arguments_hash:
            raise forbidden("confirmation_arguments_mismatch", "Tool call arguments differ from the confirmed arguments.")
        return request

    def mark_used(self, confirmation_id: str) -> ToolConfirmationRequest:
        request = self._require_request(confirmation_id)
        if request.status == ToolConfirmationStatus.used:
            raise forbidden("confirmation_already_used", "Tool call confirmation has already been used.")
        if request.status != ToolConfirmationStatus.confirmed:
            raise forbidden("confirmation_not_confirmed", "Tool call confirmation has not been confirmed.")
        request.status = ToolConfirmationStatus.used
        request.used_at = datetime.now(UTC)
        return request

    def _find_pending_request(self, *, capsule_id: str, tool_id: str, arguments_hash: str) -> ToolConfirmationRequest | None:
        for request in self.store.tool_confirmations.values():
            self._expire_if_needed(request)
            if (
                request.capsule_id == capsule_id
                and request.tool_id == tool_id
                and request.arguments_hash == arguments_hash
                and request.status == ToolConfirmationStatus.pending
            ):
                return request
        return None

    def _require_request(self, confirmation_id: str) -> ToolConfirmationRequest:
        request = self.store.tool_confirmations.get(confirmation_id)
        if request is None:
            raise not_found("confirmation_not_found", "Tool confirmation request was not found.")
        return request

    @staticmethod
    def _expire_if_needed(request: ToolConfirmationRequest) -> None:
        if request.status in {ToolConfirmationStatus.pending, ToolConfirmationStatus.confirmed} and request.expires_at <= datetime.now(UTC):
            request.status = ToolConfirmationStatus.expired

    def _validate_agent_confirmation(self, *, actor_id: str | None, request: ToolConfirmationRequest) -> None:
        if not settings.agent_confirmation_enabled:
            raise forbidden("agent_confirmation_disabled", "Agent confirmation is disabled by default.")
        agent_id = actor_id or self.default_agent_id
        policy = self.store.agent_confirmation_policies.get(agent_id)
        if policy is None:
            policy = AgentConfirmationPolicy(agent_id=agent_id)
        if not policy.can_confirm_tools:
            raise forbidden("agent_confirmation_not_allowed", "Agent is not allowed to confirm tool calls.")
        if request.risk_level in {ToolRiskLevel.l4, ToolRiskLevel.l5} and policy.require_human_for_l4_l5:
            raise forbidden("human_confirmation_required", "Human confirmation is required for L4/L5 tool calls.")
        if _RISK_ORDER[request.risk_level] > _RISK_ORDER[policy.max_confirmable_risk_level]:
            raise forbidden("agent_confirmation_risk_too_high", "Tool risk exceeds the agent confirmation policy.")

    @staticmethod
    def _preview(*, tool: Tool, decision: PolicyDecision, arguments_hash: str) -> dict[str, Any]:
        return {
            "toolName": tool.name,
            "provider": tool.provider,
            "category": tool.category,
            "riskLevel": decision.risk_level.value,
            "argumentsHash": arguments_hash,
            "possibleImpact": decision.human_reason,
            "previewType": "generic",
        }
