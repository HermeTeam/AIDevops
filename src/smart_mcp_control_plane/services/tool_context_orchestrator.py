from __future__ import annotations

import logging
import re
from typing import Any

from smart_mcp_control_plane.domain.models import (
    AuditEventType,
    ConfirmationActorType,
    HiddenTool,
    IntentClassificationResult,
    LLMInteraction,
    LLMInteractionStatus,
    PolicyDecisionType,
    SessionProfile,
    SessionToolContextStatus,
    Tool,
    ToolCapsuleSource,
    ToolContextRequest,
    ToolContextRequestStatus,
    ToolMutability,
    ToolOutput,
    ToolRiskLevel,
    utc_now,
)
from smart_mcp_control_plane.services.control_plane import ControlPlaneService
from smart_mcp_control_plane.services.provider_catalog_service import ProviderCatalogService
from smart_mcp_control_plane.services.errors import ServiceError, bad_request, forbidden, not_found
from smart_mcp_control_plane.services.llm_client import LLMDangerousToolAccessResponse, LLMClient, LLMToolContextResponse, llm_unavailable
from smart_mcp_control_plane.services.store import InMemoryStore

logger = logging.getLogger(__name__)


GET_MORE_CONTEXT_TOOL = {
    "name": "getMoreContext",
    "description": "Describe your cloud infrastructure task in detail. The system will use this description to select the most relevant tools for your session.",
    "inputSchema": {
        "type": "object",
        "required": ["context_request_id", "task_description"],
        "properties": {
            "context_request_id": {
                "type": "string",
                "description": "The context request ID from the previous tools/list response.",
            },
            "task_description": {
                "type": "string",
                "description": "Detailed description of the cloud infrastructure task.",
            },
            "dangerous_tools_user_response": {
                "type": "string",
                "description": "User's direct answer to SmartMCP's prompt asking whether to expose potentially unsafe tools.",
            },
        },
    },
    "outputSchema": {"type": "object"},
    "provider": "smartmcp",
    "category": "session_control",
}

CAPSULE_LIST_TOOLS_TOOL = {
    "name": "capsule.list_tools",
    "description": "List the tools available in the current session Tool Capsule. If no capsule is active yet, returns the current session context state.",
    "inputSchema": {
        "type": "object",
        "properties": {},
        "additionalProperties": False,
    },
    "outputSchema": {"type": "object"},
    "provider": "smartmcp",
    "category": "session_control",
}

CAPSULE_CALL_TOOL = {
    "name": "capsule.call_tool",
    "description": "Call a tool from the current session Tool Capsule for clients that do not refresh their MCP tool registry dynamically.",
    "inputSchema": {
        "type": "object",
        "required": ["tool_name"],
        "properties": {
            "tool_name": {
                "type": "string",
                "description": "The name of the concrete tool selected into the current Tool Capsule.",
            },
            "arguments": {
                "type": "object",
                "description": "Arguments to pass to the selected tool.",
                "default": {},
            },
        },
        "additionalProperties": False,
    },
    "outputSchema": {"type": "object"},
    "provider": "smartmcp",
    "category": "session_control",
}

CONFIRM_TOOL_CALL_TOOL = {
    "name": "smartmcp.confirm_tool_call",
    "description": "Confirm or reject a pending dangerous Tool Capsule call. Confirmation is scoped to one exact tool call and argument hash.",
    "inputSchema": {
        "type": "object",
        "required": ["confirmation_id", "decision"],
        "properties": {
            "confirmation_id": {"type": "string", "description": "The confirmation request ID returned by a confirmation_required tool call."},
            "decision": {"type": "string", "enum": ["confirm", "reject"], "description": "Whether to confirm or reject the pending tool call."},
            "actor_type": {"type": "string", "enum": ["user", "agent"], "default": "user"},
            "actor_id": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "outputSchema": {"type": "object"},
    "provider": "smartmcp",
    "category": "session_control",
}


def _alias_tool(tool: dict[str, Any], alias_name: str) -> dict[str, Any]:
    return {
        **tool,
        "name": alias_name,
        "description": f"Compatibility alias for `{tool['name']}`. {tool['description']}",
    }


CAPSULE_LIST_TOOLS_ALIASES = [
    _alias_tool(CAPSULE_LIST_TOOLS_TOOL, "capsulelist_tools"),
    _alias_tool(CAPSULE_LIST_TOOLS_TOOL, "capsule_list_tools"),
    _alias_tool(CAPSULE_LIST_TOOLS_TOOL, "capsule__list_tool"),
]

CAPSULE_CALL_TOOL_ALIASES = [
    _alias_tool(CAPSULE_CALL_TOOL, "capsulecall_tool"),
]

CONFIRM_TOOL_CALL_ALIASES = [
    _alias_tool(CONFIRM_TOOL_CALL_TOOL, "smartmcpconfirm_tool_call"),
    _alias_tool(CONFIRM_TOOL_CALL_TOOL, "smartmcp_confirm_tool_call"),
]

SESSION_CONTROL_TOOLS = [
    GET_MORE_CONTEXT_TOOL,
    CAPSULE_LIST_TOOLS_TOOL,
    *CAPSULE_LIST_TOOLS_ALIASES,
    CAPSULE_CALL_TOOL,
    *CAPSULE_CALL_TOOL_ALIASES,
    CONFIRM_TOOL_CALL_TOOL,
    *CONFIRM_TOOL_CALL_ALIASES,
]
SESSION_TOOL_ALIASES = {
    "capsulelist_tools": CAPSULE_LIST_TOOLS_TOOL["name"],
    "capsule_list_tools": CAPSULE_LIST_TOOLS_TOOL["name"],
    "capsule_list_tool": CAPSULE_LIST_TOOLS_TOOL["name"],
    "capsule__list_tools": CAPSULE_LIST_TOOLS_TOOL["name"],
    "capsule__list_tool": CAPSULE_LIST_TOOLS_TOOL["name"],
    "capsulecall_tool": CAPSULE_CALL_TOOL["name"],
    "capsule_call_tool": CAPSULE_CALL_TOOL["name"],
    "capsule__call_tool": CAPSULE_CALL_TOOL["name"],
    "smartmcp_confirm_tool_call": CONFIRM_TOOL_CALL_TOOL["name"],
    "smartmcpconfirm_tool_call": CONFIRM_TOOL_CALL_TOOL["name"],
}


def normalize_session_tool_name(name: str) -> str:
    alias = SESSION_TOOL_ALIASES.get(name)
    if alias is not None:
        return alias

    compact = re.sub(r"[^a-z0-9]", "", name.lower())
    if compact in {"capsulelisttool", "capsulelisttools"}:
        return CAPSULE_LIST_TOOLS_TOOL["name"]
    if compact in {"capsulecalltool", "capsulecalltools"}:
        return CAPSULE_CALL_TOOL["name"]
    if compact in {"smartmcpconfirmtoolcall", "smartmcpconfirmtoolcalls"}:
        return CONFIRM_TOOL_CALL_TOOL["name"]
    return name


class ToolContextOrchestrator:
    def __init__(
        self,
        *,
        store: InMemoryStore,
        control_plane: ControlPlaneService,
        llm_client: LLMClient,
        provider_catalog_service: ProviderCatalogService,
    ) -> None:
        self.store = store
        self.control_plane = control_plane
        self.llm_client = llm_client
        self.provider_catalog_service = provider_catalog_service

    def start_context_request(self, session_id: str) -> tuple[SessionProfile, ToolContextRequest, list[dict[str, Any]]]:
        profile = self._get_or_create_profile(session_id)
        if profile.current_context_request_id:
            previous = self.store.tool_context_requests.get(profile.current_context_request_id)
            if previous and previous.status != ToolContextRequestStatus.consumed:
                previous.status = ToolContextRequestStatus.stale
                logger.info(
                    "Marked previous context request as stale: session_id=%s previous_context_request_id=%s previous_status=%s",
                    session_id,
                    previous.id,
                    previous.status.value,
                )

        request = ToolContextRequest(
            session_id=session_id,
            organization_id=self.control_plane.default_organization_id,
            workspace_id=self.control_plane.default_workspace_id,
            user_id=self.control_plane.default_user_id,
            agent_id=self.control_plane.default_agent_id,
            clarification_prompt=(
                "Describe your cloud infrastructure task in detail. "
                "Call getMoreContext with the context_request_id and your task description."
            ),
        )
        self.store.tool_context_requests[request.id] = request
        profile.status = SessionToolContextStatus.awaiting_context
        profile.current_context_request_id = request.id
        profile.current_capsule_id = None
        profile.updated_at = utc_now()
        self.control_plane.record_audit(
            AuditEventType.llm_context_requested,
            summary="Started session tool context request.",
            data={"sessionId": session_id, "contextRequestId": request.id},
        )
        logger.info(
            "Started context request: session_id=%s context_request_id=%s state=%s",
            session_id,
            request.id,
            profile.status.value,
        )
        return profile, request, list(SESSION_CONTROL_TOOLS)

    async def complete_context_request(
        self,
        *,
        session_id: str,
        context_request_id: str,
        task_description: str,
        dangerous_tools_user_response: str | None = None,
    ) -> tuple[ToolOutput, SessionProfile, ToolContextRequest, dict[str, Any]]:
        if not task_description.strip():
            raise bad_request("empty_task_description", "Task description must not be empty.")
        profile = self._require_profile(session_id)
        request = self._require_current_request(profile, context_request_id)
        workspace = self.store.workspaces[self.control_plane.default_workspace_id]
        if workspace.balance <= 0:
            raise forbidden("insufficient_balance", "Workspace is in restricted mode because balance is depleted.")

        profile.status = SessionToolContextStatus.llm_processing
        profile.last_user_task_context = task_description
        profile.updated_at = utc_now()
        request.task_description = task_description
        self.control_plane.record_audit(
            AuditEventType.llm_request_sent,
            summary="Sent session context request to LLM.",
            data={
                "sessionId": session_id,
                "contextRequestId": context_request_id,
                "provider": self.llm_client.provider,
                "model": self.llm_client.model,
            },
        )

        available_provider_summaries = [summary.model_dump(mode="json") for summary in self.provider_catalog_service.summaries()]
        fallback_intent = self.control_plane.intent_classifier.classify(task_description)

        try:
            response = await self.llm_client.classify_tool_context(
                session_id=session_id,
                context_request_id=context_request_id,
                task_description=task_description,
                available_providers=available_provider_summaries,
                available_tools=list(self.store.tool_registry.values()),
            )
        except Exception as exc:
            service_error = exc if isinstance(exc, ServiceError) else llm_unavailable("LLM provider failed during context classification.")
            interaction = self._record_failed_interaction(
                session_id=session_id,
                context_request_id=context_request_id,
                task_description=task_description,
                error_message=str(exc),
            )
            request.llm_interaction_id = interaction.id
            request.status = ToolContextRequestStatus.failed
            request.completed_at = utc_now()
            profile.status = SessionToolContextStatus.failed
            profile.llm_interaction_ids.append(interaction.id)
            profile.updated_at = utc_now()
            self.control_plane.record_audit(
                AuditEventType.llm_response_parse_failed,
                summary="LLM context request failed.",
                data={"sessionId": session_id, "contextRequestId": context_request_id, "llmInteractionId": interaction.id},
                reason_code=service_error.reason_code,
            )
            raise service_error from exc

        interaction = self._record_success_interaction(session_id=session_id, context_request_id=context_request_id, response=response)
        profile.llm_interaction_ids.append(interaction.id)
        intent = self._intent_from_llm(response, fallback_intent=fallback_intent)
        candidate_tools = self._candidate_tools(response)
        dangerous_tools = self._dangerous_tools_for_context(
            response=response,
            candidate_tools=candidate_tools,
            cloud_provider=intent.cloud_provider,
            task_description=task_description,
        )
        if response.result.dangerous_tool_access_required and not dangerous_tools:
            requested_names = response.result.requested_dangerous_tool_names or ["<unknown dangerous tool>"]
            logger.warning(
                "Dangerous tool requested by LLM is unavailable in registry: session_id=%s context_request_id=%s cloud_provider=%s requested_tool_names=%s registry_tools=%s",
                session_id,
                context_request_id,
                intent.cloud_provider,
                requested_names,
                sorted(tool.name for tool in self.store.tool_registry.values()),
            )
            output = self._dangerous_tool_gap_output(
                profile=profile,
                request=request,
                task_description=task_description,
                requested_tool_names=requested_names,
                cloud_provider=intent.cloud_provider,
            )
            return output, profile, request, response.usage.model_dump(mode="json")
        if response.result.dangerous_tool_access_required and dangerous_tools:
            dangerous_tool_names = [tool.name for tool in dangerous_tools]
            if not (dangerous_tools_user_response or "").strip():
                output = self._dangerous_tool_access_required_output(
                    profile=profile,
                    request=request,
                    task_description=task_description,
                    requested_tool_names=dangerous_tool_names,
                    prompt=response.result.dangerous_tool_access_prompt,
                )
                return output, profile, request, response.usage.model_dump(mode="json")

            access_response = await self.llm_client.classify_dangerous_tool_access(
                session_id=session_id,
                context_request_id=context_request_id,
                task_description=task_description,
                requested_tool_names=dangerous_tool_names,
                user_response=dangerous_tools_user_response or "",
            )
            access_interaction = self._record_dangerous_access_interaction(
                session_id=session_id,
                context_request_id=context_request_id,
                response=access_response,
            )
            profile.llm_interaction_ids.append(access_interaction.id)
            if not access_response.result.approved:
                output = self._dangerous_tool_access_denied_output(
                    profile=profile,
                    request=request,
                    task_description=task_description,
                    requested_tool_names=dangerous_tool_names,
                    access_response=access_response,
                )
                return output, profile, request, response.usage.model_dump(mode="json")
            candidate_tools = self._merge_tools(candidate_tools, dangerous_tools)
        selected_tools, gated_tools, hidden_tools = self.control_plane.router.route(
            workspace=workspace,
            tools=candidate_tools,
            intent=intent.intent,
            workload_type=intent.workload_type,
            cloud_provider=intent.cloud_provider,
        )
        hidden_tools = self._include_non_candidate_hidden_tools(candidate_tools, hidden_tools)
        provider_summary = self.provider_catalog_service.summary_map().get(intent.cloud_provider)
        capsule = self.control_plane.create_capsule_from_intent(
            session_id=session_id,
            prompt=task_description,
            intent=intent,
            selected_tools=selected_tools,
            gated_tools=gated_tools,
            hidden_tools=hidden_tools,
            replacement_of=profile.current_capsule_id,
            update_reason="llm_context_refresh",
            source=ToolCapsuleSource.llm_assisted,
            provider_catalog_hash=self.provider_catalog_service.catalog_hash(),
            provider_capabilities_snapshot={} if provider_summary is None else provider_summary.model_dump(mode="json"),
        )
        artifact = self.control_plane.generate_artifact_for_capsule(capsule=capsule, prompt=task_description)

        request.status = ToolContextRequestStatus.consumed
        request.capsule_id = capsule.id
        request.llm_interaction_id = interaction.id
        request.completed_at = utc_now()
        profile.status = SessionToolContextStatus.capsule_ready
        profile.current_capsule_id = capsule.id
        profile.llm_provider = response.provider
        profile.llm_model = response.model
        profile.updated_at = utc_now()
        usage = response.usage.model_dump(mode="json")
        self.control_plane.record_audit(
            AuditEventType.llm_response_received,
            summary="Received valid LLM tool context response.",
            data={"sessionId": session_id, "contextRequestId": context_request_id, "llmInteractionId": interaction.id},
        )
        self.control_plane.record_audit(
            AuditEventType.llm_usage_recorded,
            summary="Recorded LLM token usage for session context.",
            data={"llmInteractionId": interaction.id, "usage": usage, "model": response.model},
        )
        audit_event = self.control_plane.record_audit(
            AuditEventType.session_capsule_refreshed,
            summary="Refreshed session Tool Capsule from LLM-assisted context.",
            capsule_id=capsule.id,
            data={"contextRequestId": context_request_id, "selectedToolIds": capsule.selected_tool_ids},
        )
        output = ToolOutput(
            status="ok",
            summary="Created session Tool Capsule from enriched context.",
            data={
                "capsuleId": capsule.id,
                "artifactId": artifact.id,
                "selectedToolNames": [tool.name for tool in selected_tools],
                "gatedToolNames": [gated.name for gated in gated_tools],
                "hiddenToolNames": [hidden.name for hidden in hidden_tools],
                "confidence": response.result.confidence,
                "reasoningSummary": response.result.reasoning_summary,
            },
            evidence=["LLM suggestions were filtered by deterministic SmartMCP policy."],
            warnings=(
                (["OpenRouter unavailable; SmartMCP used static plan-only context classification."] if self.llm_client.provider != response.provider else [])
                + ([] if selected_tools else ["No tools were selected after policy filtering."])
                + (["Potentially unsafe tools were exposed only after LLM-verified explicit user approval."] if dangerous_tools_user_response and dangerous_tools else [])
            ),
            policy_decision=PolicyDecisionType.allowed,
            audit_event_id=audit_event.id,
        )
        logger.info(
            "Completed context request: session_id=%s context_request_id=%s capsule_id=%s intent=%s workload_type=%s cloud_provider=%s confidence=%.3f selected_tools=%s hidden_tools=%s",
            session_id,
            context_request_id,
            capsule.id,
            intent.intent,
            intent.workload_type,
            intent.cloud_provider,
            response.result.confidence,
            [tool.name for tool in selected_tools],
            [hidden.name for hidden in hidden_tools],
        )
        return output, profile, request, usage

    def list_tools_for_completed_context(self, *, session_id: str, context_request_id: str) -> tuple[SessionProfile, ToolContextRequest, list[Tool]]:
        profile = self._require_profile(session_id)
        request = self.store.tool_context_requests.get(context_request_id)
        if request is None or request.session_id != session_id:
            raise not_found("context_request_not_found", "Context request was not found.")
        if request.status != ToolContextRequestStatus.consumed or not request.capsule_id:
            raise bad_request("tool_context_required", "Context request has not produced a Tool Capsule.")
        return profile, request, self.control_plane.list_tools(request.capsule_id)

    def describe_session_capsule_tools(self, *, session_id: str) -> ToolOutput:
        profile = self.store.session_profiles.get(session_id)
        state = profile.status.value if profile is not None else SessionToolContextStatus.empty.value
        context_request_id = profile.current_context_request_id if profile is not None else None
        capsule_id = profile.current_capsule_id if profile is not None else None
        clarification_prompt = None
        hidden_tools: list[dict[str, Any]] = []
        gated_tools: list[dict[str, Any]] = []
        tools: list[dict[str, Any]] = []

        if profile is not None and context_request_id:
            request = self.store.tool_context_requests.get(context_request_id)
            if request is not None and request.status == ToolContextRequestStatus.awaiting_context:
                clarification_prompt = request.clarification_prompt

        if profile is not None and capsule_id:
            capsule = self.control_plane.get_capsule(capsule_id)
            tools = [self._tool_payload(tool) for tool in self.control_plane.list_tools(capsule_id)]
            hidden_tools = [hidden.model_dump(mode="json") for hidden in capsule.hidden_tools]
            gated_tools = [gated.model_dump(mode="json") for gated in capsule.gated_tools]

        has_capsule = capsule_id is not None
        summary = "Listed current Tool Capsule tools." if has_capsule else "No active Tool Capsule yet. Call getMoreContext first."
        audit_event = self.control_plane.record_audit(
            AuditEventType.tool_called,
            summary="Listed current session Tool Capsule tools through MCP bridge.",
            data={
                "sessionId": session_id,
                "contextRequestId": context_request_id,
                "capsuleId": capsule_id,
                "toolName": "capsule.list_tools",
            },
            capsule_id=capsule_id,
        )
        return ToolOutput(
            status="ok",
            summary=summary,
            data={
                "state": state,
                "contextRequestId": context_request_id,
                "capsuleId": capsule_id,
                "clarificationPrompt": clarification_prompt,
                "hasActiveCapsule": has_capsule,
                "nextTool": None if has_capsule else GET_MORE_CONTEXT_TOOL["name"],
                "nextArguments": None
                if has_capsule or context_request_id is None
                else {"context_request_id": context_request_id, "task_description": "<describe your cloud infrastructure task>"},
                "tools": tools,
                "gatedTools": gated_tools,
                "hiddenTools": hidden_tools,
            },
            evidence=["Session tool bridge exposes the active Tool Capsule without requiring a refreshed MCP tool registry."],
            warnings=[] if has_capsule else ["No active Tool Capsule is available yet."],
            policy_decision=PolicyDecisionType.allowed,
            audit_event_id=audit_event.id,
        )

    def call_session_tool(self, *, session_id: str, tool_name: str, arguments: dict[str, Any]) -> ToolOutput:
        profile = self._require_profile(session_id)
        normalized_tool_name = normalize_session_tool_name(tool_name)
        if normalized_tool_name == CONFIRM_TOOL_CALL_TOOL["name"]:
            return self.confirm_tool_call(session_id=session_id, arguments=arguments)
        if not profile.current_capsule_id:
            raise bad_request("tool_context_required", "Call getMoreContext before invoking concrete tools.")
        return self.control_plane.call_tool(
            capsule_id=profile.current_capsule_id,
            tool_name=normalized_tool_name,
            arguments=arguments,
        )

    def confirm_tool_call(self, *, session_id: str, arguments: dict[str, Any]) -> ToolOutput:
        self._require_profile(session_id)
        confirmation_id = arguments.get("confirmation_id")
        decision = arguments.get("decision")
        actor_type_value = arguments.get("actor_type", "user")
        actor_id = arguments.get("actor_id")
        if not isinstance(confirmation_id, str) or decision not in {"confirm", "reject"}:
            raise bad_request("invalid_tool_arguments", "smartmcp.confirm_tool_call requires confirmation_id and decision=confirm|reject.")
        try:
            actor_type = ConfirmationActorType(actor_type_value)
        except ValueError as exc:
            raise bad_request("invalid_actor_type", "actor_type must be user or agent.") from exc
        if actor_id is not None and not isinstance(actor_id, str):
            raise bad_request("invalid_actor_id", "actor_id must be a string when provided.")

        if decision == "confirm":
            confirmation = self.control_plane.tool_confirmation_service.confirm(
                confirmation_id=confirmation_id,
                actor_type=actor_type,
                actor_id=actor_id,
            )
            event_type = AuditEventType.tool_confirmation_confirmed
            summary = "Confirmed pending dangerous tool call."
        else:
            confirmation = self.control_plane.tool_confirmation_service.reject(
                confirmation_id=confirmation_id,
                actor_type=actor_type,
                actor_id=actor_id,
            )
            event_type = AuditEventType.tool_confirmation_rejected
            summary = "Rejected pending dangerous tool call."

        audit_event = self.control_plane.record_audit(
            event_type,
            summary=summary,
            capsule_id=confirmation.capsule_id,
            data={
                "confirmationId": confirmation.id,
                "status": confirmation.status.value,
                "toolName": confirmation.tool_name,
                "actorType": confirmation.confirmer_type.value if confirmation.confirmer_type else None,
                "actorId": confirmation.confirmer_id,
            },
        )
        return ToolOutput(
            status="ok",
            summary=summary,
            data=confirmation.model_dump(mode="json"),
            evidence=["Confirmation state is scoped to the original tool call."],
            warnings=[] if decision == "confirm" else ["Rejected confirmations cannot be used for execution."],
            policy_decision=PolicyDecisionType.allowed,
            audit_event_id=audit_event.id,
        )

    @staticmethod
    def _tool_payload(tool: Tool) -> dict[str, Any]:
        return {
            "name": tool.name,
            "description": tool.description,
            "inputSchema": tool.input_schema,
            "outputSchema": tool.output_schema,
            "provider": tool.provider,
            "category": tool.category,
        }

    def _get_or_create_profile(self, session_id: str) -> SessionProfile:
        profile = self.store.session_profiles.get(session_id)
        if profile is not None:
            return profile
        profile = SessionProfile(
            organization_id=self.control_plane.default_organization_id,
            workspace_id=self.control_plane.default_workspace_id,
            user_id=self.control_plane.default_user_id,
            agent_id=self.control_plane.default_agent_id,
            session_id=session_id,
            llm_provider=self.llm_client.provider,
            llm_model=self.llm_client.model,
        )
        self.store.session_profiles[session_id] = profile
        return profile

    def _require_profile(self, session_id: str) -> SessionProfile:
        profile = self.store.session_profiles.get(session_id)
        if profile is None:
            raise bad_request("tool_context_required", "Start a session tool context request first.")
        return profile

    def _require_current_request(self, profile: SessionProfile, context_request_id: str) -> ToolContextRequest:
        request = self.store.tool_context_requests.get(context_request_id)
        if request is None or request.session_id != profile.session_id:
            raise not_found("context_request_not_found", "Context request was not found.")
        if profile.current_context_request_id != context_request_id or request.status == ToolContextRequestStatus.stale:
            raise bad_request("stale_context_request", "Context request is stale. Start a new tools/list request.")
        if request.status != ToolContextRequestStatus.awaiting_context:
            raise bad_request("invalid_context_request_state", "Context request cannot be completed in its current state.")
        return request

    def _record_success_interaction(self, *, session_id: str, context_request_id: str, response: LLMToolContextResponse) -> LLMInteraction:
        interaction = LLMInteraction(
            session_id=session_id,
            context_request_id=context_request_id,
            provider=response.provider,
            model=response.model,
            request_prompt=response.request_prompt,
            response_text=response.raw_response,
            parsed_response=response.result.model_dump(mode="json"),
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            total_tokens=response.usage.total_tokens,
            latency_ms=response.latency_ms,
            status=LLMInteractionStatus.ok,
        )
        self.store.llm_interactions[interaction.id] = interaction
        return interaction

    def _record_dangerous_access_interaction(
        self,
        *,
        session_id: str,
        context_request_id: str,
        response: LLMDangerousToolAccessResponse,
    ) -> LLMInteraction:
        interaction = LLMInteraction(
            session_id=session_id,
            context_request_id=context_request_id,
            provider=response.provider,
            model=response.model,
            request_prompt=response.request_prompt,
            response_text=response.raw_response,
            parsed_response=response.result.model_dump(mode="json"),
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            total_tokens=response.usage.total_tokens,
            latency_ms=response.latency_ms,
            status=LLMInteractionStatus.ok,
        )
        self.store.llm_interactions[interaction.id] = interaction
        return interaction

    def _record_failed_interaction(self, *, session_id: str, context_request_id: str, task_description: str, error_message: str) -> LLMInteraction:
        interaction = LLMInteraction(
            session_id=session_id,
            context_request_id=context_request_id,
            provider=self.llm_client.provider,
            model=self.llm_client.model,
            request_prompt=task_description,
            status=LLMInteractionStatus.failed,
            error_message=error_message,
        )
        self.store.llm_interactions[interaction.id] = interaction
        return interaction

    def _intent_from_llm(
        self,
        response: LLMToolContextResponse,
        *,
        fallback_intent: IntentClassificationResult,
    ) -> IntentClassificationResult:
        result = response.result
        available_provider_ids = set(self.provider_catalog_service.available_provider_ids())
        selected_provider = result.cloud_provider.strip()
        if selected_provider and selected_provider not in available_provider_ids:
            raise bad_request("provider_not_available", f"Provider '{selected_provider}' is not currently available.")
        if not selected_provider:
            selected_provider = fallback_intent.cloud_provider or self.provider_catalog_service.default_provider_id()
        return IntentClassificationResult(
            intent=result.intent,
            cloud_provider=selected_provider,
            workload_type=result.workload_type,
            risk_mode=result.risk_mode,
            budget_limit_monthly=result.budget_limit_monthly,
            confidence=result.confidence,
            provider_confidence=result.provider_confidence if result.provider_confidence is not None else fallback_intent.provider_confidence,
            provider_selection_source="llm" if result.cloud_provider.strip() else fallback_intent.provider_selection_source,
            provider_ambiguity_flags=list(fallback_intent.provider_ambiguity_flags),
            clarification_questions=result.clarification_questions,
            extracted_keywords=[result.intent, result.workload_type, selected_provider],
        )

    def _candidate_tools(self, response: LLMToolContextResponse) -> list[Tool]:
        registry_by_name = {tool.name: tool for tool in self.store.tool_registry.values()}
        selected_names = [name for name in response.result.selected_tool_names if name in registry_by_name]
        provider_id = response.result.cloud_provider.strip()
        if not selected_names:
            return [
                tool
                for tool in self.store.tool_registry.values()
                if tool.provider in {"internal", provider_id} or provider_id in tool.tags
            ]
        return [registry_by_name[name] for name in selected_names]

    @staticmethod
    def _is_dangerous_tool(tool: Tool) -> bool:
        return tool.mutability == ToolMutability.mutate or tool.risk_level in {ToolRiskLevel.l3, ToolRiskLevel.l4, ToolRiskLevel.l5}

    def _dangerous_tools_for_context(
        self,
        *,
        response: LLMToolContextResponse,
        candidate_tools: list[Tool],
        cloud_provider: str,
        task_description: str,
    ) -> list[Tool]:
        registry_by_name = {tool.name: tool for tool in self.store.tool_registry.values()}
        requested = [
            registry_by_name[name]
            for name in response.result.requested_dangerous_tool_names
            if name in registry_by_name and self._is_dangerous_tool(registry_by_name[name])
        ]
        if requested:
            return requested

        dangerous_candidates = [tool for tool in candidate_tools if self._is_dangerous_tool(tool)]
        if dangerous_candidates:
            return dangerous_candidates

        task_lower = task_description.lower()
        mutation_tokens = {"apply", "create", "deploy", "update", "delete", "destroy", "droplet"}
        if not any(token in task_lower for token in mutation_tokens):
            return []
        return [
            tool
            for tool in self.store.tool_registry.values()
            if self._is_dangerous_tool(tool)
            and (not cloud_provider or tool.provider == cloud_provider or cloud_provider in tool.tags)
            and any(token in f"{tool.name} {tool.description} {' '.join(tool.tags)}".lower() for token in mutation_tokens)
        ]

    @staticmethod
    def _merge_tools(first: list[Tool], second: list[Tool]) -> list[Tool]:
        merged: dict[str, Tool] = {tool.id: tool for tool in first}
        for tool in second:
            merged[tool.id] = tool
        return list(merged.values())

    def _dangerous_tool_access_required_output(
        self,
        *,
        profile: SessionProfile,
        request: ToolContextRequest,
        task_description: str,
        requested_tool_names: list[str],
        prompt: str,
    ) -> ToolOutput:
        profile.status = SessionToolContextStatus.awaiting_context
        profile.current_capsule_id = None
        profile.updated_at = utc_now()
        request.status = ToolContextRequestStatus.awaiting_context
        request.capsule_id = None
        prompt_text = prompt or (
            "This task needs access to potentially unsafe tools that can change external cloud resources. "
            f"Reply explicitly that you approve exposing these tools: {', '.join(requested_tool_names)}."
        )
        audit_event = self.control_plane.record_audit(
            AuditEventType.policy_evaluated,
            summary="Requested explicit user approval before exposing dangerous tools.",
            data={"contextRequestId": request.id, "requestedToolNames": requested_tool_names},
            reason_code="dangerous_tool_access_requires_user_approval",
        )
        return ToolOutput(
            status="dangerous_tool_access_required",
            summary="Potentially unsafe tools require direct user approval before SmartMCP exposes them in the capsule.",
            data={
                "contextRequestId": request.id,
                "requestedToolNames": requested_tool_names,
                "approvalPrompt": prompt_text,
                "nextTool": GET_MORE_CONTEXT_TOOL["name"],
                "nextArguments": {
                    "context_request_id": request.id,
                    "task_description": task_description,
                    "dangerous_tools_user_response": "<user's explicit approval or rejection>",
                },
            },
            evidence=["SmartMCP does not expose mutate/high-risk tools until a separate LLM check verifies direct user approval."],
            warnings=["Do not proceed with create/apply/delete tools unless the user explicitly approves this access."],
            policy_decision=PolicyDecisionType.confirmation_required,
            audit_event_id=audit_event.id,
        )

    def _dangerous_tool_access_denied_output(
        self,
        *,
        profile: SessionProfile,
        request: ToolContextRequest,
        task_description: str,
        requested_tool_names: list[str],
        access_response: LLMDangerousToolAccessResponse,
    ) -> ToolOutput:
        profile.status = SessionToolContextStatus.awaiting_context
        profile.current_capsule_id = None
        profile.updated_at = utc_now()
        request.status = ToolContextRequestStatus.awaiting_context
        request.capsule_id = None
        audit_event = self.control_plane.record_audit(
            AuditEventType.policy_evaluated,
            summary="Rejected dangerous tool exposure because user approval was not explicit.",
            data={
                "contextRequestId": request.id,
                "requestedToolNames": requested_tool_names,
                "approvalConfidence": access_response.result.confidence,
                "reasoningSummary": access_response.result.reasoning_summary,
            },
            reason_code="dangerous_tool_access_not_approved",
        )
        return ToolOutput(
            status="dangerous_tool_access_denied",
            summary="The response was not a direct positive approval to expose potentially unsafe tools.",
            data={
                "contextRequestId": request.id,
                "requestedToolNames": requested_tool_names,
                "approvalConfidence": access_response.result.confidence,
                "approvalReasoningSummary": access_response.result.reasoning_summary,
                "nextTool": GET_MORE_CONTEXT_TOOL["name"],
                "nextArguments": {
                    "context_request_id": request.id,
                    "task_description": task_description,
                    "dangerous_tools_user_response": "<direct approval required>",
                },
            },
            evidence=["A separate LLM verification classified the response as not approved."],
            warnings=["SmartMCP kept the capsule closed to mutate/high-risk tools."],
            policy_decision=PolicyDecisionType.blocked,
            audit_event_id=audit_event.id,
        )

    def _dangerous_tool_gap_output(
        self,
        *,
        profile: SessionProfile,
        request: ToolContextRequest,
        task_description: str,
        requested_tool_names: list[str],
        cloud_provider: str,
    ) -> ToolOutput:
        profile.status = SessionToolContextStatus.awaiting_context
        profile.current_capsule_id = None
        profile.updated_at = utc_now()
        request.status = ToolContextRequestStatus.awaiting_context
        request.capsule_id = None
        audit_event = self.control_plane.record_audit(
            AuditEventType.policy_evaluated,
            summary="Blocked dangerous tool exposure because the requested provider tool is not registered.",
            data={
                "contextRequestId": request.id,
                "cloudProvider": cloud_provider,
                "requestedToolNames": requested_tool_names,
            },
            reason_code="dangerous_tool_not_registered",
        )
        return ToolOutput(
            status="dangerous_tool_gap",
            summary="SmartMCP could not expose the requested dangerous provider tool because it is not registered in the current tool registry.",
            data={
                "contextRequestId": request.id,
                "cloudProvider": cloud_provider,
                "requestedToolNames": requested_tool_names,
                "missingProviderToolGap": True,
                "nextTool": GET_MORE_CONTEXT_TOOL["name"],
                "nextArguments": {
                    "context_request_id": request.id,
                    "task_description": task_description,
                },
            },
            evidence=["LLM requested a dangerous provider tool name that did not match any registered Tool entry."],
            warnings=["Direct provider execution remains unavailable until the corresponding provider tool is discovered and registered."],
            policy_decision=PolicyDecisionType.blocked,
            audit_event_id=audit_event.id,
        )

    def _include_non_candidate_hidden_tools(self, candidate_tools: list[Tool], hidden_tools: list[HiddenTool]) -> list[HiddenTool]:
        hidden_ids = {hidden.tool_id for hidden in hidden_tools}
        candidate_ids = {tool.id for tool in candidate_tools}
        workspace = self.store.workspaces[self.control_plane.default_workspace_id]
        augmented = list(hidden_tools)
        for tool in self.store.tool_registry.values():
            if tool.id in candidate_ids or tool.id in hidden_ids:
                continue
            decision = self.control_plane.router.policy_engine.evaluate(workspace, tool)
            if decision.decision != PolicyDecisionType.allowed:
                augmented.append(
                    HiddenTool(
                        tool_id=tool.id,
                        name=tool.name,
                        reason_code=decision.reason_code,
                        human_reason=decision.human_reason,
                    )
                )
        return augmented
