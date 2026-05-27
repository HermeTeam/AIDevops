from __future__ import annotations

from fastapi import APIRouter, FastAPI

from smart_mcp_control_plane.api.schemas import (
    ApprovalRequestPayload,
    ApprovalResponse,
    AuditListResponse,
    BillingResponse,
    CloudAccountResponse,
    ConnectAwsAccountRequest,
    HealthResponse,
    PlanRequest,
    PlanResponse,
    ToolCallRequest,
    ToolCallResponse,
    ToolsListResponse,
)
from smart_mcp_control_plane.services.bootstrap import AppState
from smart_mcp_control_plane.services.errors import ServiceError


def create_router(app_state: AppState) -> APIRouter:
    router = APIRouter()
    service = app_state.service

    @router.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(status="ok", service="smart-mcp-control-plane")

    @router.post("/api/cloud-accounts/aws/connect", response_model=CloudAccountResponse, tags=["cloud-accounts"])
    def connect_aws_account(payload: ConnectAwsAccountRequest) -> CloudAccountResponse:
        try:
            account = service.connect_aws_account(account_name=payload.account_name, external_id=payload.external_id)
            return CloudAccountResponse(cloud_account=account)
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.post("/api/control-plane/plan", response_model=PlanResponse, tags=["control-plane"])
    def plan(payload: PlanRequest) -> PlanResponse:
        try:
            capsule, artifact = service.plan(prompt=payload.prompt, session_id=payload.session_id)
            return PlanResponse(capsule=capsule, artifact=artifact)
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.get("/mcp/tools/list/{capsule_id}", response_model=ToolsListResponse, tags=["mcp"])
    def list_tools(capsule_id: str) -> ToolsListResponse:
        try:
            tools = service.list_tools(capsule_id)
            return ToolsListResponse(
                tools=[
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "inputSchema": tool.input_schema,
                        "outputSchema": tool.output_schema,
                        "provider": tool.provider,
                        "category": tool.category,
                    }
                    for tool in tools
                ]
            )
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.post("/mcp/tools/call/{capsule_id}", response_model=ToolCallResponse, tags=["mcp"])
    def call_tool(capsule_id: str, payload: ToolCallRequest) -> ToolCallResponse:
        try:
            result = service.call_tool(capsule_id=capsule_id, tool_name=payload.tool_name, arguments=payload.arguments)
            return ToolCallResponse(result=result)
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.get("/api/tool-capsules/{capsule_id}", response_model=dict, tags=["governance"])
    def get_capsule(capsule_id: str) -> dict:
        try:
            capsule = service.get_capsule(capsule_id)
            return {"capsule": capsule}
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.get("/api/artifacts/{artifact_id}", response_model=dict, tags=["artifacts"])
    def get_artifact(artifact_id: str) -> dict:
        try:
            artifact = service.get_artifact(artifact_id)
            return {"artifact": artifact}
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.get("/api/audit-events", response_model=AuditListResponse, tags=["audit"])
    def list_audit_events() -> AuditListResponse:
        return AuditListResponse(items=service.list_audit_events())

    @router.get("/api/billing/summary", response_model=BillingResponse, tags=["billing"])
    def billing_summary() -> BillingResponse:
        return BillingResponse(billing=service.get_billing_summary())

    @router.post("/api/approvals", response_model=ApprovalResponse, tags=["approvals"])
    def create_approval(payload: ApprovalRequestPayload) -> ApprovalResponse:
        try:
            approval = service.create_approval_request(
                capsule_id=payload.capsule_id,
                artifact_id=payload.artifact_id,
                policy_reason=payload.policy_reason,
            )
            return ApprovalResponse(approval=approval)
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    return router


def mount_router(app: FastAPI, app_state: AppState) -> None:
    app.include_router(create_router(app_state))
