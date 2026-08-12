from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from smart_mcp_control_plane.domain.models import ApprovalRequest, ArtifactBundle, AuditEvent, BillingSummary, CloudAccount, McpServer, ToolCapsule, ToolConfirmationRequest, ToolOutput
from smart_mcp_control_plane.domain.conversation import ConversationMessage, ConversationThread


class StreamChatRequest(BaseModel):
    prompt: str
    session_id: str = Field(default="default-session")
    thread_id: str | None = None


class ThreadListResponse(BaseModel):
    threads: list[ConversationThread]


class ThreadCreateRequest(BaseModel):
    title: str = "New planning run"


class ThreadUpdateRequest(BaseModel):
    title: str | None = None


class ThreadDetailResponse(BaseModel):
    thread: ConversationThread
    messages: list[ConversationMessage]


class MessageCreateRequest(BaseModel):
    role: str
    text: str


class MessageResponse(BaseModel):
    message: ConversationMessage


class HealthResponse(BaseModel):
    status: str
    service: str


class ConnectCloudAccountRequest(BaseModel):
    provider: str = "aws"
    account_name: str
    external_id: str | None = None


class ConnectAwsAccountRequest(BaseModel):
    account_name: str
    external_id: str | None = None


class AwsOnboardRequest(BaseModel):
    account_name: str
    role_arn: str
    external_id: str
    region: str = "us-east-1"
    session_name: str | None = None


class CloudAccountHealthResponse(BaseModel):
    health: dict[str, Any]


class CloudAccountDisconnectResponse(BaseModel):
    cloud_account: CloudAccount
    message: str


class CloudAccountReconnectResponse(BaseModel):
    cloud_account: CloudAccount


class CloudAccountDetailResponse(BaseModel):
    cloud_account: CloudAccount


class PlanRequest(BaseModel):
    prompt: str
    session_id: str = Field(default="default-session")
    thread_id: str | None = None


class PlanResponse(BaseModel):
    capsule: ToolCapsule
    artifact: ArtifactBundle


class ToolsListResponse(BaseModel):
    tools: list[dict[str, Any]]


class SessionToolsListResponse(BaseModel):
    tools: list[dict[str, Any]]
    state: str
    session_id: str
    context_request_id: str | None = None
    capsule_id: str | None = None
    clarification_prompt: str | None = None


class ToolCallRequest(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class SessionToolCallResponse(BaseModel):
    result: ToolOutput
    state: str
    context_request_id: str | None = None
    capsule_id: str | None = None
    llm_usage: dict[str, Any] | None = None


class AuditListResponse(BaseModel):
    items: list[AuditEvent]


class ApprovalRequestPayload(BaseModel):
    capsule_id: str
    artifact_id: str | None = None
    policy_reason: str = "manual_review_requested"


class ApprovalResponse(BaseModel):
    approval: ApprovalRequest


class ToolConfirmationListResponse(BaseModel):
    items: list[ToolConfirmationRequest]


class ToolConfirmationResponse(BaseModel):
    confirmation: ToolConfirmationRequest


class ToolConfirmationDecisionRequest(BaseModel):
    actor_type: str = "user"
    actor_id: str | None = None


class BillingResponse(BaseModel):
    billing: BillingSummary


class CloudAccountResponse(BaseModel):
    cloud_account: CloudAccount


class ToolCallResponse(BaseModel):
    result: ToolOutput


class McpServerListResponse(BaseModel):
    servers: list[McpServer]


class McpServerConnectRequest(BaseModel):
    catalog_id: str


class McpServerConnectResponse(BaseModel):
    server: McpServer
    tools_discovered: int


class ConnectAllRequest(BaseModel):
    env_overrides: dict[str, str] = Field(default_factory=dict)
