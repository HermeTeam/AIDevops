from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(UTC)


class PolicyMode(str, Enum):
    read_only = "read_only"
    plan_only = "plan_only"
    review_first = "review_first"


class ToolRiskLevel(str, Enum):
    l0 = "L0"
    l1 = "L1"
    l2 = "L2"
    l3 = "L3"
    l4 = "L4"
    l5 = "L5"


class ToolMutability(str, Enum):
    read = "read"
    plan = "plan"
    mutate = "mutate"


class ToolStatus(str, Enum):
    active = "active"
    deprecated = "deprecated"
    disabled = "disabled"


class PolicyDecisionType(str, Enum):
    allowed = "allowed"
    hidden = "hidden"
    blocked = "blocked"
    confirmation_required = "confirmation_required"
    approval_required = "approval_required"


class CloudAccountStatus(str, Enum):
    onboarding = "onboarding"
    connected_read_only = "connected_read_only"
    disconnected = "disconnected"
    error = "error"
    expired = "expired"


class AuditEventType(str, Enum):
    request_received = "request_received"
    cloud_account_connected = "cloud_account_connected"
    intent_classified = "intent_classified"
    policy_evaluated = "policy_evaluated"
    capsule_created = "capsule_created"
    artifact_created = "artifact_created"
    tool_called = "tool_called"
    approval_requested = "approval_requested"
    tool_confirmation_requested = "tool_confirmation_requested"
    tool_confirmation_confirmed = "tool_confirmation_confirmed"
    tool_confirmation_rejected = "tool_confirmation_rejected"
    tool_confirmation_expired = "tool_confirmation_expired"
    tool_confirmation_used = "tool_confirmation_used"
    tool_execution_blocked = "tool_execution_blocked"
    tool_execution_started = "tool_execution_started"
    tool_execution_completed = "tool_execution_completed"
    tool_execution_failed = "tool_execution_failed"
    mcp_discovery_started = "mcp_discovery_started"
    mcp_discovery_completed = "mcp_discovery_completed"
    mcp_discovery_failed = "mcp_discovery_failed"
    llm_context_requested = "llm_context_requested"
    llm_request_sent = "llm_request_sent"
    llm_response_received = "llm_response_received"
    llm_response_parse_failed = "llm_response_parse_failed"
    llm_usage_recorded = "llm_usage_recorded"
    session_capsule_refreshed = "session_capsule_refreshed"
    session_terminated = "session_terminated"
    aws_session_obtained = "aws_session_obtained"
    aws_session_expired = "aws_session_expired"
    aws_connection_health_check = "aws_connection_health_check"
    aws_account_disconnected = "aws_account_disconnected"
    aws_account_reconnected = "aws_account_reconnected"
    aws_connection_validated = "aws_connection_validated"
    aws_connection_failed = "aws_connection_failed"


class SessionToolContextStatus(str, Enum):
    empty = "empty"
    awaiting_context = "awaiting_context"
    llm_processing = "llm_processing"
    capsule_ready = "capsule_ready"
    failed = "failed"


class LLMInteractionStatus(str, Enum):
    ok = "ok"
    failed = "failed"


class ToolContextRequestStatus(str, Enum):
    awaiting_context = "awaiting_context"
    consumed = "consumed"
    stale = "stale"
    failed = "failed"


class ToolCapsuleSource(str, Enum):
    rule_based = "rule_based"
    llm_assisted = "llm_assisted"


class BaseEntity(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: datetime = Field(default_factory=utc_now)


class Organization(BaseEntity):
    name: str


class Workspace(BaseEntity):
    organization_id: str
    name: str
    policy_mode: PolicyMode = PolicyMode.plan_only
    balance: int = 500


class User(BaseEntity):
    organization_id: str
    workspace_id: str
    email: str
    role: str = "admin"


class Agent(BaseEntity):
    workspace_id: str
    name: str
    kind: str = "mcp_client"


class ClientIntegration(BaseEntity):
    workspace_id: str
    agent_id: str
    client_name: str
    protocol: str = "mcp"


class CloudAccount(BaseEntity):
    workspace_id: str
    provider: str
    account_name: str
    onboarding_mode: str = "oidc_read_only"
    status: str = "connected_read_only"
    external_id: str | None = None
    role_arn: str | None = None
    region: str | None = None
    account_id: str | None = None
    credentials_expire_at: datetime | None = None
    last_health_check_at: datetime | None = None
    connection_error: str | None = None
    session_name: str | None = None

    @property
    def is_connected(self) -> bool:
        return self.status == CloudAccountStatus.connected_read_only.value

    @property
    def is_credentials_expired(self) -> bool:
        if self.credentials_expire_at is None:
            return False
        return datetime.now(UTC) >= self.credentials_expire_at


class Tool(BaseModel):
    id: str
    name: str
    description: str
    provider: str
    category: str
    risk_level: ToolRiskLevel
    required_permissions: list[str]
    mutability: ToolMutability
    supported_modes: list[PolicyMode]
    tags: list[str] = Field(default_factory=list)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    version: str = "1.0.0"
    status: ToolStatus = ToolStatus.active


class IntentClassificationResult(BaseModel):
    intent: str
    cloud_provider: str
    workload_type: str
    risk_mode: PolicyMode
    budget_limit_monthly: int | None = None
    confidence: float
    provider_confidence: float | None = None
    provider_selection_source: str = "fallback"
    provider_ambiguity_flags: list[str] = Field(default_factory=list)
    ambiguity_flags: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    extracted_keywords: list[str] = Field(default_factory=list)


class PolicyDecision(BaseModel):
    tool_id: str
    decision: PolicyDecisionType
    reason_code: str
    human_reason: str
    risk_level: ToolRiskLevel


class HiddenTool(BaseModel):
    tool_id: str
    name: str
    reason_code: str
    human_reason: str


class GatedTool(BaseModel):
    tool_id: str
    name: str
    decision: PolicyDecisionType
    reason_code: str
    human_reason: str
    risk_level: ToolRiskLevel
    required_confirmation: bool = False
    required_approval: bool = False


class ToolCapsule(BaseEntity):
    version: int = 1
    organization_id: str
    workspace_id: str
    user_id: str
    agent_id: str
    session_id: str
    context_fingerprint: str
    selected_tool_ids: list[str]
    gated_tools: list[GatedTool] = Field(default_factory=list)
    hidden_tools: list[HiddenTool]
    policy_mode: PolicyMode
    risk_boundaries: list[str]
    intent: IntentClassificationResult
    provider_catalog_hash: str | None = None
    provider_capabilities_snapshot: dict[str, Any] = Field(default_factory=dict)
    expires_at: datetime
    replacement_of: str | None = None
    update_reason: str = "initial"
    source: ToolCapsuleSource = ToolCapsuleSource.rule_based


class SessionProfile(BaseEntity):
    organization_id: str
    workspace_id: str
    user_id: str
    agent_id: str
    session_id: str
    status: SessionToolContextStatus = SessionToolContextStatus.empty
    current_context_request_id: str | None = None
    current_capsule_id: str | None = None
    last_user_task_context: str | None = None
    llm_provider: str = "openrouter"
    llm_model: str | None = None
    llm_interaction_ids: list[str] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=utc_now)


class ToolContextRequest(BaseEntity):
    session_id: str
    organization_id: str
    workspace_id: str
    user_id: str
    agent_id: str
    status: ToolContextRequestStatus = ToolContextRequestStatus.awaiting_context
    clarification_prompt: str
    task_description: str | None = None
    capsule_id: str | None = None
    llm_interaction_id: str | None = None
    completed_at: datetime | None = None


class LLMInteraction(BaseEntity):
    session_id: str
    context_request_id: str
    provider: str
    model: str
    request_prompt: str
    response_text: str | None = None
    parsed_response: dict[str, Any] | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: int | None = None
    status: LLMInteractionStatus
    error_message: str | None = None


class CostEstimate(BaseModel):
    currency: str = "USD"
    monthly_estimate_low: float
    monthly_estimate_high: float
    assumptions: list[str]
    high_cost_components: list[str]
    budget_limit_monthly: int | None = None
    within_budget: bool | None = None
    label: str = "estimate_only"


class SecurityFinding(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    severity: str
    category: str
    summary: str
    evidence: str
    recommended_action: str
    affected_entity: str


class ArtifactBundle(BaseEntity):
    capsule_id: str
    workspace_id: str
    workload_type: str
    adr_summary: str
    terraform_hcl: str
    validation_result: dict[str, Any]
    cost_estimate: CostEstimate
    security_findings: list[SecurityFinding]
    diagram_spec: dict[str, Any] | None = None


class AuditEvent(BaseEntity):
    event_type: AuditEventType
    organization_id: str
    workspace_id: str
    user_id: str
    agent_id: str
    capsule_id: str | None = None
    artifact_id: str | None = None
    summary: str
    reason_code: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class ApprovalRequest(BaseEntity):
    workspace_id: str
    requester_user_id: str
    agent_id: str
    capsule_id: str
    artifact_id: str | None = None
    policy_reason: str
    status: str = "pending_review"
    cost_impact_summary: str | None = None
    security_summary: str | None = None


class ToolConfirmationStatus(str, Enum):
    pending = "pending"
    confirmed = "confirmed"
    rejected = "rejected"
    expired = "expired"
    used = "used"


class ConfirmationActorType(str, Enum):
    user = "user"
    agent = "agent"


class AgentConfirmationPolicy(BaseModel):
    agent_id: str
    can_confirm_tools: bool = False
    max_confirmable_risk_level: ToolRiskLevel = ToolRiskLevel.l2
    allowed_tool_categories: list[str] = Field(default_factory=list)
    denied_tool_categories: list[str] = Field(default_factory=list)
    require_human_for_l4_l5: bool = True


class ToolConfirmationRequest(BaseEntity):
    organization_id: str
    workspace_id: str
    session_id: str
    capsule_id: str
    requester_user_id: str | None = None
    requester_agent_id: str | None = None
    confirmer_type: ConfirmationActorType | None = None
    confirmer_id: str | None = None
    tool_id: str
    tool_name: str
    provider: str
    server_id: str | None = None
    risk_level: ToolRiskLevel
    decision: PolicyDecisionType
    reason_code: str
    human_reason: str
    arguments: dict[str, Any]
    arguments_hash: str
    preview: dict[str, Any] = Field(default_factory=dict)
    status: ToolConfirmationStatus = ToolConfirmationStatus.pending
    confirmation_token_hash: str | None = None
    expires_at: datetime
    confirmed_at: datetime | None = None
    used_at: datetime | None = None


class McpServerTransport(str, Enum):
    stdio = "stdio"
    http = "http"
    remote_via_proxy = "remote_via_proxy"


class McpServerConnectionState(str, Enum):
    disconnected = "disconnected"
    connecting = "connecting"
    connected = "connected"
    error = "error"


class McpServer(BaseEntity):
    provider: str
    catalog_id: str
    name: str
    owner: str
    status: str
    transport: McpServerTransport
    source: str
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    url: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    connection_state: McpServerConnectionState = McpServerConnectionState.disconnected
    discovered_tool_ids: list[str] = Field(default_factory=list)
    connection_error: str | None = None
    mcp_server_key: str = ""


class ProviderCatalogSummary(BaseModel):
    provider_id: str
    display_name: str
    catalog_present: bool
    server_count: int
    available_categories: list[str] = Field(default_factory=list)
    supports_internal_planning_profile: bool = False
    connection_ready: bool = False
    missing_requirements: list[str] = Field(default_factory=list)


class BillingSummary(BaseModel):
    workspace_id: str
    current_plan: str = "beta-foundation"
    balance: int
    restricted_mode: bool
    low_balance_threshold: int = 50


class ToolOutput(BaseModel):
    status: str
    summary: str
    data: dict[str, Any]
    evidence: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    policy_decision: PolicyDecisionType
    audit_event_id: str
