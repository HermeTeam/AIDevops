from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from smart_mcp_control_plane.domain.models import ApprovalRequest, ArtifactBundle, AuditEvent, BillingSummary, CloudAccount, ToolCapsule, ToolOutput


class HealthResponse(BaseModel):
    status: str
    service: str


class ConnectAwsAccountRequest(BaseModel):
    account_name: str
    external_id: str | None = None


class PlanRequest(BaseModel):
    prompt: str
    session_id: str = Field(default="default-session")


class PlanResponse(BaseModel):
    capsule: ToolCapsule
    artifact: ArtifactBundle


class ToolsListResponse(BaseModel):
    tools: list[dict[str, Any]]


class ToolCallRequest(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class AuditListResponse(BaseModel):
    items: list[AuditEvent]


class ApprovalRequestPayload(BaseModel):
    capsule_id: str
    artifact_id: str | None = None
    policy_reason: str = "manual_review_requested"


class ApprovalResponse(BaseModel):
    approval: ApprovalRequest


class BillingResponse(BaseModel):
    billing: BillingSummary


class CloudAccountResponse(BaseModel):
    cloud_account: CloudAccount


class ToolCallResponse(BaseModel):
    result: ToolOutput
