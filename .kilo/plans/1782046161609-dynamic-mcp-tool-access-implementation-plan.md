# Implementation Plan: Dynamic MCP Tool Access With Explicit Confirmation Gates

## Goal

Implement fully dynamic MCP tool access driven by the user or agent prompt while preserving deterministic safety controls. Smart MCP should discover and select relevant MCP tools on demand, expose safe tools directly, and require explicit confirmation and/or approval before any dangerous tool call is executed.

Primary reference document: `docs/Dynamic_MCP_Tool_Access_Plan_ru.md`.

## Current State

- `Tool Capsule` is already session-scoped and stores `selected_tool_ids`, `hidden_tools`, `policy_mode`, `risk_boundaries`, intent and TTL in `src/smart_mcp_control_plane/domain/models.py`.
- `getMoreContext` in `src/smart_mcp_control_plane/services/tool_context_orchestrator.py` performs LLM-assisted tool selection, but only over tools already present in `store.tool_registry`.
- MCP server discovery exists in `src/smart_mcp_control_plane/services/server_manager.py`, but it is not part of the `getMoreContext` pipeline unless servers were already connected/discovered.
- `PolicyEngine` in `src/smart_mcp_control_plane/services/policy.py` currently hides every `ToolMutability.mutate` tool and hides `L4/L5`, so dangerous tools cannot be confirmation-gated yet.
- `ApprovalRequest` exists but is governance-only. It does not create an execution grant.
- MCP HTTP supports session tools and advertises `tools.listChanged`, but dynamic `tools/list_changed` notification behavior is not implemented.

## Design Decisions

- Dynamic discovery may expand the candidate tool set, but it must never grant execution by itself.
- LLM tool selection remains advisory. Final decisions are made by deterministic policy at selection time and again at call time.
- Dangerous tools should no longer be blindly hidden. They should be represented as gated tools with `confirmation_required` or `approval_required`, unless workspace/org policy explicitly blocks or hides them.
- Confirmation is scoped to one exact call: session, capsule, tool, canonical argument hash, actor and TTL.
- Confirmation is not the same as approval. Confirmation authorizes one concrete call after the user/agent sees the exact risk and arguments. Approval is a governance grant for higher-risk tools or policy scopes.
- Agent confirmation must be disabled or conservative by default. Human confirmation remains the default for high-risk actions.
- Agent confirmation must be represented by an explicit `AgentConfirmationPolicy`; default behavior requires human confirmation for L4/L5 actions.
- Dynamic discovery must not start arbitrary MCP server processes without sandboxing controls: command allowlists, environment isolation and process lifecycle management are required before broad discovery rollout.
- Backward-compatible clients should continue using `capsule.list_tools` and `capsule.call_tool` if they cannot refresh MCP tools dynamically.

## Affected Areas

- Domain models: `src/smart_mcp_control_plane/domain/models.py`
- In-memory store: `src/smart_mcp_control_plane/services/store.py`
- Policy engine: `src/smart_mcp_control_plane/services/policy.py`
- Tool routing: `src/smart_mcp_control_plane/services/router.py`
- Control plane execution: `src/smart_mcp_control_plane/services/control_plane.py`
- Tool context orchestration: `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`
- MCP server discovery/execution: `src/smart_mcp_control_plane/services/server_manager.py`
- LLM contract: `src/smart_mcp_control_plane/services/llm_client.py`
- App bootstrap: `src/smart_mcp_control_plane/services/bootstrap.py`
- REST API: `src/smart_mcp_control_plane/api/router.py`, `src/smart_mcp_control_plane/api/schemas.py`
- MCP HTTP: `src/smart_mcp_control_plane/api/mcp_http_handler.py`
- Config: `src/smart_mcp_control_plane/config.py`
- Tests: `tests/test_api.py`, `tests/test_mcp_http.py`, `tests/test_llm_tool_context.py`, new focused unit tests.

## Phase 1: Foundation Models And Policy States

1. Add `confirmation_required` to `PolicyDecisionType`.
2. Add audit event types for confirmation and dynamic discovery:
   - `tool_confirmation_requested`
   - `tool_confirmation_confirmed`
   - `tool_confirmation_rejected`
   - `tool_confirmation_expired`
   - `tool_confirmation_used`
   - `tool_execution_blocked`
   - `tool_execution_started`
   - `tool_execution_completed`
   - `tool_execution_failed`
   - `mcp_discovery_started`
   - `mcp_discovery_completed`
   - `mcp_discovery_failed`
3. Add `ToolConfirmationStatus`, `ConfirmationActorType`, and `ToolConfirmationRequest` models.
4. Add a `GatedTool` model with `tool_id`, `name`, `decision`, `reason_code`, `human_reason`, `risk_level`, `required_confirmation`, `required_approval`.
5. Extend `ToolCapsule` with `gated_tools: list[GatedTool] = Field(default_factory=list)` and keep `hidden_tools` for compatibility.
6. Add `tool_confirmations: dict[str, ToolConfirmationRequest]` to `InMemoryStore`.
7. Add config flags:
   - `dynamic_tool_access_enabled: bool = True`
   - `dangerous_tools_visible_with_gates: bool = True`
   - `tool_confirmation_ttl_minutes: int = 10`
   - `tool_confirmation_require_phrase_for_l4_l5: bool = True`
   - `agent_confirmation_enabled: bool = False`
   - `approval_required_for_l5: bool = True`
8. Update `PolicyEngine.evaluate` so read/plan tools still return `allowed`, disabled/read-only violations return `blocked`, mutating or L3/L4 tools return `confirmation_required`, and L5 returns `approval_required` when `approval_required_for_l5` is enabled.
9. Keep an explicit `hidden` path only for tools disabled by policy or intentionally not exposed.
10. Add unit tests for all policy states.

Validation:

- `pytest tests/test_api.py tests/test_llm_tool_context.py`
- New policy tests proving mutating tools are gated, not executed or silently allowed.

## Phase 2: Confirmation Service Without Dangerous Execution Bypass

1. Create `src/smart_mcp_control_plane/services/tool_confirmation.py`.
2. Implement canonical argument hashing with `json.dumps(arguments, sort_keys=True, separators=(",", ":"))` and SHA-256.
3. Implement creation of `ToolConfirmationRequest` with exact binding to `organization_id`, `workspace_id`, `session_id`, `capsule_id`, `tool_id`, `tool_name`, `arguments_hash`, `risk_level`, expiry and preview.
4. Generate a one-time confirmation token and store only its hash if token-based confirmation is used.
5. Add methods to confirm, reject, expire and mark confirmation as used.
6. Add `smartmcp.confirm_tool_call` to session-control tools in `tool_context_orchestrator.py`.
7. Extend REST schemas and endpoints:
   - `GET /api/tool-confirmations`
   - `GET /api/tool-confirmations/{confirmation_id}`
   - `POST /api/tool-confirmations/{confirmation_id}/confirm`
   - `POST /api/tool-confirmations/{confirmation_id}/reject`
8. Update `ControlPlaneService.call_tool` to re-evaluate policy at call time.
9. If a selected or gated tool requires confirmation and no valid confirmation is supplied, do not execute it. Return `ToolOutput(status="confirmation_required", policy_decision=confirmation_required, data={...})` with `confirmationId`, `argumentsHash`, `expiresAt`, preview and `nextTool`.
10. Ensure the legacy `/mcp/tools/call/{capsule_id}` path and the session `capsule.call_tool` path both go through the same confirmation gate.
11. Add audit events when confirmation is requested, confirmed, rejected and blocked.

Validation:

- First dangerous call returns `confirmation_required` and does not execute `_execute_tool` or external MCP call.
- Wrong session/capsule/tool/arguments hash cannot confirm.
- Expired confirmation cannot confirm.
- Rejected confirmation blocks execution.

## Phase 2.5: Agent Confirmation Policy

1. Add a minimal `AgentConfirmationPolicy` model or service-owned policy structure with:
   - `agent_id: str`
   - `can_confirm_tools: bool = False`
   - `max_confirmable_risk_level: ToolRiskLevel = ToolRiskLevel.l2`
   - `allowed_tool_categories: list[str] = Field(default_factory=list)`
   - `denied_tool_categories: list[str] = Field(default_factory=list)`
   - `require_human_for_l4_l5: bool = True`
2. Store the initial policy in memory or derive it from config until persistent agent policy is introduced.
3. Update `ToolConfirmationService.confirm` so an actor with `actor_type="agent"` is accepted only when:
   - `agent_confirmation_enabled` is true;
   - an explicit policy exists for the agent;
   - `can_confirm_tools` is true;
   - the tool risk is not above `max_confirmable_risk_level`;
   - the tool category is allowed and not denied;
   - `require_human_for_l4_l5` does not block the requested risk level.
4. Keep default behavior human-first: agents can request dangerous actions, but cannot confirm L4/L5 actions unless a future explicit delegation model changes that.
5. Record actor type and actor id in every confirmation audit event.

Validation:

- Agent confirmation is rejected by default.
- Agent confirmation for L3 is accepted only when explicitly enabled and policy allows it.
- Agent confirmation for L4/L5 is rejected when `require_human_for_l4_l5=True`.
- Human confirmation behavior remains unchanged.

## Phase 3: Confirmed Execution

1. Add support for passing `confirmation_id` through tool call arguments or reserved metadata. Prefer a reserved key such as `_smartmcp_confirmation_id` and strip it before calling the external MCP tool.
2. In `ControlPlaneService.call_tool`, validate confirmation before execution:
   - status is `confirmed`;
   - TTL has not expired;
   - confirmation belongs to the same session, capsule and tool;
   - canonical arguments hash matches after removing Smart MCP metadata;
   - confirmation has not been used.
3. Execute the tool only after validation passes.
4. Mark confirmation as `used` only after successful handoff to `_execute_tool`. If external execution fails, keep an auditable failure event and decide whether the confirmation should still be considered used. Recommended default: mark used once execution starts to prevent replay.
5. Emit `tool_execution_started`, `tool_execution_completed` or `tool_execution_failed` audit events.
6. Redact sensitive arguments in audit logs before storing them.
7. Add tests for replay protection, tampered arguments, expired confirmation and successful one-time execution.

Validation:

- Valid confirmation executes exactly once.
- Reuse returns forbidden.
- Arguments tampering returns forbidden.
- Existing safe tools still execute without confirmation.

## Phase 4: Tool Capsule V2 Routing

1. Update router output to produce three categories internally: allowed tools, gated tools and hidden/blocked tools.
2. Keep `selected_tool_ids` for allowed tools.
3. Add policy-gated tools to `capsule.gated_tools` instead of `hidden_tools` when `dangerous_tools_visible_with_gates` is enabled.
4. Update `create_capsule_from_intent` to accept `gated_tools`.
5. Update capsule audit data to include selected/gated/hidden counts.
6. Update `list_tools` and MCP `tools/list` behavior:
   - Allowed tools are exposed normally.
   - Gated tools are exposed with explicit warning text in description if the client cannot receive custom metadata.
   - Hidden/blocked tools are not exposed as callable tools.
7. Update `describe_session_capsule_tools` to return allowed, gated and hidden/blocked tools separately.
8. Ensure direct calls to gated tools are resolved from `capsule.gated_tools`, then routed through confirmation/approval enforcement.

Validation:

- Gated tools are visible with warning metadata.
- Gated tools cannot execute without confirmation.
- Hidden/blocked tools still return deterministic forbidden/not found behavior.

## Phase 5: Dynamic MCP Discovery In `getMoreContext`

1. Add config flags:
   - `dynamic_tool_discovery_enabled: bool = True`
   - `dynamic_tool_discovery_max_servers: int = 5`
   - `dynamic_tool_discovery_timeout_seconds: int = 10`
   - `dynamic_tool_discovery_cache_ttl_seconds: int = 300`
   - `dynamic_tool_discovery_include_mutating_tools: bool = True`
2. Create `src/smart_mcp_control_plane/services/dynamic_tool_discovery.py`.
3. Implement `DynamicToolDiscoveryService.discover_for_task(session_id, task_description, fallback_intent)`.
4. Select provider candidates from fallback intent, enabled providers and prompt keywords.
5. Select MCP server candidates by provider and catalog category. Enforce max servers and timeout boundaries.
6. Connect and discover tools on demand through `ServerManager.discover_tools`.
7. Store discovered tools in `store.tool_registry`.
8. Return a `DynamicDiscoveryResult` containing candidate tools, connected servers, failed servers, discovery warnings and catalog hash/snapshot.
9. Record discovery audit events.
10. Inject `DynamicToolDiscoveryService` in `bootstrap.py` and pass it into `ToolContextOrchestrator`.
11. In `complete_context_request`, run dynamic discovery before calling the LLM and pass discovered candidates as `available_tools`.
12. Keep a fallback to current registry behavior when dynamic discovery is disabled or discovery fails.

Validation:

- `getMoreContext` can surface tools discovered during the same request.
- Failed MCP server discovery does not fail the whole session unless no safe tools remain.
- LLM receives only scoped candidate tools, not the entire global registry by default.

## Phase 6: Tool Risk Classification And Namespacing

1. Create `src/smart_mcp_control_plane/services/tool_risk_classifier.py`.
2. Move current keyword-based `_infer_risk_level` and `_infer_mutability` logic behind this classifier as fallback behavior.
3. Add room for provider/catalog risk overrides even if the first implementation only supports an in-memory mapping.
4. Classify input schemas for destructive fields such as `delete`, `force`, `apply`, `write`, `policy`, `iam`, `role`, `network`, `public`, `bucket`, `instance`, `database`.
5. Make the classifier return `confidence: float` and `evidence: list[str]` so policy decisions can be audited and low-confidence classifications can be reviewed.
6. Modify `ServerManager._tool_from_discovery` to use the classifier.
7. Include source server information and original MCP tool name in tool metadata. If adding fields to `Tool` is too large for this phase, encode stable metadata in tags and maintain an internal lookup map.
8. Add namespaced display names for externally discovered tools. Recommended convention: `<provider>.<catalog_or_server>.<tool_name>` for the exposed MCP name, with the original MCP name stored separately for server execution.
9. Separate internal execution identity from display identity:
   - execute by stable `tool.id`;
   - expose a stable namespaced tool name to MCP clients;
   - keep original MCP tool name for `ServerManager.call_tool`;
   - keep compact/fuzzy name resolution only as compatibility fallback.
10. Reject ambiguous tool names instead of picking the first match.

Validation:

- Discovered delete/apply/update tools are gated.
- Risk classification output includes confidence and evidence.
- Namespaced tool names are stable and collision-resistant.
- Ambiguous tool names do not execute accidentally.
- Existing internal tools keep their behavior.

## Phase 6.5: MCP Server Sandboxing

1. Treat sandboxing as security-critical before enabling broad dynamic discovery for stdio MCP servers.
2. Add command allowlist controls for catalog-provided stdio and proxy commands. Unknown commands must be blocked or require explicit operator configuration.
3. Add environment isolation:
   - allow only explicitly configured environment variables;
   - do not pass the full process environment by default;
   - redact secret-like values from logs and audit data;
   - reject unresolved required environment variables with a clear discovery failure.
4. Add process lifecycle controls:
   - connect timeout;
   - list-tools timeout;
   - call-tool timeout;
   - cleanup on disconnect/session expiry;
   - cleanup on discovery failure;
   - bounded number of concurrently started MCP server processes.
5. Add catalog trust metadata or a minimal internal allowlist for providers/servers eligible for dynamic start.
6. Ensure dynamic discovery degrades safely: failed or blocked server startup should produce discovery warnings and audit events, not broad fallback access.
7. Add tests with fake stdio server definitions for allowed command, blocked command, missing env and timeout cleanup paths.

Validation:

- Dynamic discovery cannot start arbitrary commands from catalog data.
- Secrets are not logged during discovery or tool execution.
- Failed server startup is audited and does not expose unsafe tools.
- Server process lifecycle is cleaned up on failure and disconnect.

## Phase 7: Approval Grants For High-Risk Tools

1. Extend `ApprovalRequest` with approval/rejection timestamps, approver identity, expiry, grant scope, bound tool id and bound arguments hash.
2. Add REST endpoints:
   - `GET /api/approvals/{approval_id}`
   - `GET /api/approvals?status=pending_review`
   - `POST /api/approvals/{approval_id}/approve`
   - `POST /api/approvals/{approval_id}/reject`
3. Add a helper service or methods to match active approval grants to a specific tool call.
4. Update `ControlPlaneService.call_tool` so `approval_required` returns an approval-required output or creates a scoped approval request instead of executing.
5. For L5 and production-like destructive operations, require approval first and confirmation second.
6. Keep current `governance.create_approval` behavior compatible, but update its messaging to clarify whether it creates a grant-capable request.
7. Define approval grant scope semantics explicitly:
   - exact-match grant: bound to one workspace/session/capsule/tool/arguments hash; this is the default for destructive actions;
   - broader workspace-level grant: time-bounded and explicitly scoped by workspace id, provider, tool ids or categories, maximum risk level and optional resource selectors;
   - broader grants must never bypass confirmation for L5 or destructive actions;
   - broader grants require a human approver by default;
   - every grant must have `expires_at` and audit-visible scope data.
8. Reject ambiguous or under-scoped approvals. If the requested action cannot be matched to an active exact or broader grant, return `approval_required` instead of executing.

Validation:

- L5 tool cannot execute with confirmation alone.
- Approved grant must match session/capsule/tool/arguments hash or approved broader scope.
- Rejected or expired approval blocks execution.
- Broader workspace-level grants are time-bounded, scoped and audited.

## Phase 7.5: Provider-Specific Execution Preview

1. Add an execution preview layer used before confirmation and approval prompts.
2. Keep a generic preview fallback for all tools with provider, tool name, risk, arguments hash and possible impact.
3. Add provider/category-specific preview implementations incrementally:
   - Terraform: run or consume plan output where available; summarize create/update/delete counts and affected resource addresses;
   - AWS: extract account, region, ARN/resource identifiers and likely affected resources from arguments or dry-run/read-only calls;
   - object storage: show bucket/key/prefix scope;
   - databases: show database/table/collection and operation type when available.
4. The preview must not mutate external systems. If preview requires external provider access, it must use read-only or dry-run calls only.
5. Store preview data in `ToolConfirmationRequest.preview` and include it in REST/MCP confirmation-required responses.
6. If provider-specific preview fails, fall back to generic preview and include a warning.

Validation:

- Terraform previews summarize plan impact without applying changes.
- AWS previews include affected account/region/resource identifiers when derivable.
- Preview failure does not execute the dangerous tool.
- Confirmation responses clearly identify when preview is generic vs provider-specific.

## Phase 8: MCP HTTP Protocol Polish

1. Update `McpHttpHandler._handle_tools_list` to include session-control tools and current capsule allowed/gated tools.
2. Add warning text to gated tool descriptions for clients that ignore extra metadata.
3. Implement `smartmcp.confirm_tool_call` handling in `_handle_tools_call`.
4. Preserve `capsule.call_tool` fallback and ensure it can pass confirmation metadata.
5. Implement or document `notifications/tools/list_changed` behavior. If full SSE notification delivery is not implemented in this phase, add a clear TODO and ensure clients can refresh via `tools/list` after `getMoreContext`.
6. Normalize REST and MCP HTTP behavior for session refresh: define when `tools/list` starts a new context request versus returns current capsule tools.

Validation:

- MCP HTTP flow can request context, receive dynamic tools, request confirmation and execute after valid confirmation.
- Clients without dynamic registry can still use capsule bridge.

## Phase 9: LLM Contract Updates

1. Update `LLMToolContextResult` with optional advisory fields:
   - `requested_dangerous_tools: list[str]`
   - `requires_user_confirmation: bool`
   - `tool_selection_reason_codes: dict[str, str]`
2. Update `build_tool_context_prompt`:
   - LLM may suggest dangerous tools only when the task explicitly asks for mutating work.
   - LLM must prefer read/plan alternatives when they satisfy the task.
   - LLM must not claim dangerous tools can execute without confirmation.
   - LLM output remains advisory and deterministic policy is final.
3. Update tests with fake LLM responses that suggest dangerous tools and verify deterministic policy gates them.

Validation:

- Unsafe LLM suggestions cannot bypass policy.
- Safe LLM suggestions still produce normal capsules.

## Phase 10: Frontend UX

1. Add `frontend/src/features/confirmations/`.
2. Add API client methods for confirmation list/detail/confirm/reject.
3. Add a pending confirmations panel or page with risk badge, tool name, provider, arguments preview, affected resources if present, expiry and confirm/reject actions.
4. Update approvals UI so it can show grant scope, expiry, linked capsule/tool call and approve/reject actions.
5. Update Tool Capsule UI to show allowed, confirmation-required, approval-required and hidden/blocked groups.
6. Use explicit copy: confirmations authorize one exact call and do not create blanket access.

Validation:

- User can see and confirm/reject pending dangerous actions.
- UI does not imply approvals or confirmations grant broad cloud access.

## Security And Failure Modes To Preserve

- No dangerous external MCP call without call-time policy evaluation.
- No dangerous execution without matching confirmation when confirmation is required.
- No L5 execution without approval when approval is required.
- Confirmation is exact, expiring and one-time use.
- Hidden/blocked tools remain non-callable through all endpoints.
- Stale or expired capsules cannot execute confirmed calls.
- Confirmation from another session, capsule, tool or arguments hash is invalid.
- Agent self-confirmation remains disabled unless a future explicit agent delegation policy enables it.
- Discovery failures should degrade to known safe tools, not to broad unsafe access.
- Secrets in arguments/results must be redacted from audit logs.
- Dynamic MCP discovery must obey server sandboxing controls before starting stdio processes.
- Broader approval grants must be explicit, time-bounded and audited; exact-match grants remain the default for destructive actions.

## Explicit Deferred Items

These items are intentionally deferred from the first implementation slices, but must remain visible as follow-up work:

- `ToolRiskMetadata` as a persistent model attached to tools or stored in a durable risk registry.
- `blocked_tools` in `ToolCapsule` as a separate list from `hidden_tools` and `gated_tools`.
- Full `notifications/tools/list_changed` SSE delivery for MCP clients; until implemented, clients must refresh with `tools/list` or use `capsule.list_tools`.
- Persistence migration from in-memory store to PostgreSQL/MongoDB for confirmations, approvals, discovery cache, audit events and risk metadata.

## Test Plan

Run after relevant phases:

```bash
pytest tests/test_api.py
pytest tests/test_llm_tool_context.py
pytest tests/test_mcp_http.py
```

Add focused tests:

- `tests/test_policy.py` for policy decisions.
- `tests/test_tool_confirmation.py` for canonical hash, TTL, confirm/reject, replay and tampering.
- `tests/test_agent_confirmation_policy.py` for agent confirmation defaults and risk caps.
- `tests/test_dynamic_tool_discovery.py` with fake MCP server/discovery paths.
- `tests/test_mcp_server_sandboxing.py` for command allowlist, env isolation and lifecycle cleanup.
- `tests/test_execution_preview.py` for generic and provider-specific preview fallbacks.
- Extend MCP HTTP tests for `confirmation_required`, `smartmcp.confirm_tool_call` and confirmed execution.

Security regression scenarios:

- Direct `/mcp/tools/call/{capsule_id}` cannot bypass confirmation.
- Session `capsule.call_tool` cannot bypass confirmation.
- Gated tool visible in `tools/list` cannot execute without confirmation.
- Reused confirmation fails.
- Modified arguments after confirmation fail.
- Expired confirmation fails.
- Expired capsule fails even with valid confirmation.
- LLM-selected dangerous tool is gated by deterministic policy.
- Agent cannot confirm L4/L5 by default.
- Broader approval grants cannot bypass L5 confirmation.
- Dynamic discovery cannot start blocked MCP server commands.

## Rollout Strategy

1. Ship Phase 1 and Phase 2 first without enabling dangerous execution after confirmation if risk needs to stay minimal.
2. Add Phase 2.5 before agent confirmations are accepted. Keep agent confirmation disabled by default.
3. Enable confirmed execution only after replay/tampering/expiry tests pass.
4. Enable dynamic discovery with conservative limits and fallback to static registry.
5. Complete Phase 6.5 sandboxing before enabling broad stdio MCP server auto-start.
6. Keep `mcp_auto_connect_servers` default behavior unchanged unless explicitly changed by config.
7. Gate risky behavior behind config flags so deployments can fall back to current plan-only posture.
8. Add frontend confirmation UX before enabling production-like dangerous actions.

## Open Questions For Implementation

- Persistence remains in-memory in the current code. Production durable storage for confirmations, approvals and audit events is out of scope for the first implementation unless explicitly requested.
- Agent delegation policy should default to disabled. The minimal Phase 2.5 policy only allows explicitly configured low-risk agent confirmation; richer delegation can be added after human confirmation works.
- Full SSE `tools/list_changed` delivery can be deferred if `tools/list` refresh and capsule bridge remain reliable.
- Provider-specific execution preview can start generic and become richer per provider/tool category later.

## First Implementation Slice

Start with a safe foundation PR:

1. Add new enums/models/store fields/config.
2. Change `PolicyEngine` so mutating/L4/L5 tools become gated decisions instead of always hidden.
3. Add `ToolConfirmationService` without executing dangerous tools yet.
4. Update `ControlPlaneService.call_tool` to return `confirmation_required` for gated tools.
5. Add tests proving dangerous tools do not execute and safe tools still work.

This slice prepares the system for dynamic execution without opening a direct apply path.
