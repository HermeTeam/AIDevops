from __future__ import annotations

from fastapi import APIRouter, FastAPI

from smart_mcp_control_plane.api.mcp_http_handler import McpHttpHandler
from smart_mcp_control_plane.api.mcp_http_router import create_mcp_http_router
from smart_mcp_control_plane.api.schemas import (
    ApprovalRequestPayload,
    ApprovalResponse,
    AuditListResponse,
    AwsOnboardRequest,
    BillingResponse,
    CloudAccountDetailResponse,
    CloudAccountDisconnectResponse,
    CloudAccountHealthResponse,
    CloudAccountReconnectResponse,
    CloudAccountResponse,
    ConnectAllRequest,
    ConnectCloudAccountRequest,
    ConnectAwsAccountRequest,
    HealthResponse,
    McpServerConnectResponse,
    McpServerListResponse,
    PlanRequest,
    PlanResponse,
    MessageCreateRequest,
    MessageResponse,
    StreamChatRequest,
    SessionToolCallResponse,
    SessionToolsListResponse,
    ThreadCreateRequest,
    ThreadDetailResponse,
    ThreadListResponse,
    ThreadUpdateRequest,
    ToolCallRequest,
    ToolCallResponse,
    ToolConfirmationDecisionRequest,
    ToolConfirmationListResponse,
    ToolConfirmationResponse,
    ToolsListResponse,
)
from smart_mcp_control_plane.domain.conversation import (
    ContentPartType,
    ConversationMessage,
    ConversationThread,
    MessageContentPart,
    MessageRole,
)
from smart_mcp_control_plane.domain.models import AuditEventType, ConfirmationActorType, McpServerConnectionState
from smart_mcp_control_plane.services.bootstrap import AppState
from smart_mcp_control_plane.services.errors import ServiceError, bad_request, not_found
from smart_mcp_control_plane.services.tool_context_orchestrator import CAPSULE_CALL_TOOL, CAPSULE_LIST_TOOLS_TOOL, CONFIRM_TOOL_CALL_TOOL, normalize_session_tool_name


def create_router(app_state: AppState) -> APIRouter:
    router = APIRouter()
    service = app_state.service
    tool_context_orchestrator = app_state.tool_context_orchestrator
    streaming = app_state.streaming
    conversation_repo = app_state.conversation_repo
    default_workspace = service.default_workspace_id
    default_org = service.default_organization_id
    default_user = service.default_user_id
    default_agent = service.default_agent_id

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

    @router.post("/api/cloud-accounts/aws/onboard", response_model=CloudAccountResponse, tags=["cloud-accounts"])
    def onboard_aws_account(payload: AwsOnboardRequest) -> CloudAccountResponse:
        """Onboard an AWS account via STS AssumeRole with External ID.

        This is the primary secure onboarding path for AWS. The customer creates
        an IAM role in their account with a trust policy that includes the AI DevOps
        External ID, and this endpoint assumes that role to obtain temporary
        read-only credentials.
        """
        try:
            account = service.onboard_aws_via_assume_role(
                account_name=payload.account_name,
                role_arn=payload.role_arn,
                external_id=payload.external_id,
                region=payload.region,
                session_name=payload.session_name,
            )
            return CloudAccountResponse(cloud_account=account)
        except (ValueError, ServiceError) as exc:
            if isinstance(exc, ValueError):
                raise bad_request("aws_onboard_failed", str(exc)).to_http_exception() from exc
            raise exc.to_http_exception() from exc

    @router.get("/api/cloud-accounts/{account_id}", response_model=CloudAccountDetailResponse, tags=["cloud-accounts"])
    def get_cloud_account(account_id: str) -> CloudAccountDetailResponse:
        try:
            account = service.get_cloud_account(account_id)
            return CloudAccountDetailResponse(cloud_account=account)
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.get("/api/cloud-accounts/{account_id}/health", response_model=CloudAccountHealthResponse, tags=["cloud-accounts"])
    def get_cloud_account_health(account_id: str) -> CloudAccountHealthResponse:
        try:
            health = service.check_cloud_account_health(account_id)
            return CloudAccountHealthResponse(health=health)
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.post("/api/cloud-accounts/{account_id}/disconnect", response_model=CloudAccountDisconnectResponse, tags=["cloud-accounts"])
    def disconnect_cloud_account_endpoint(account_id: str) -> CloudAccountDisconnectResponse:
        try:
            account = service.disconnect_cloud_account(account_id)
            return CloudAccountDisconnectResponse(
                cloud_account=account,
                message=f"Account {account.account_name} disconnected. All cached credentials discarded.",
            )
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.post("/api/cloud-accounts/{account_id}/reconnect", response_model=CloudAccountReconnectResponse, tags=["cloud-accounts"])
    def reconnect_cloud_account_endpoint(account_id: str) -> CloudAccountReconnectResponse:
        try:
            account = service.reconnect_cloud_account(account_id)
            return CloudAccountReconnectResponse(cloud_account=account)
        except (ValueError, ServiceError) as exc:
            if isinstance(exc, ValueError):
                raise bad_request("aws_reconnect_failed", str(exc)).to_http_exception() from exc
            raise exc.to_http_exception() from exc

    @router.post("/api/cloud-accounts/connect", response_model=CloudAccountResponse, tags=["cloud-accounts"])
    def connect_cloud_account(payload: ConnectCloudAccountRequest) -> CloudAccountResponse:
        try:
            account = service.connect_cloud_account(
                provider=payload.provider,
                account_name=payload.account_name,
                external_id=payload.external_id,
            )
            return CloudAccountResponse(cloud_account=account)
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.post("/api/control-plane/plan", response_model=PlanResponse, tags=["control-plane"])
    async def plan(payload: PlanRequest) -> PlanResponse:
        try:
            capsule, artifact = service.plan(prompt=payload.prompt, session_id=payload.session_id)
            if payload.thread_id:
                thread = await conversation_repo.get_thread(payload.thread_id)
                if thread and not thread.archived:
                    if capsule.id not in thread.capsule_ids:
                        thread.capsule_ids.append(capsule.id)
                    if artifact.id not in thread.artifact_ids:
                        thread.artifact_ids.append(artifact.id)
                    await conversation_repo.add_message(
                        ConversationMessage(
                            thread_id=thread.id,
                            role=MessageRole.user,
                            content_parts=[MessageContentPart(type=ContentPartType.text, text=payload.prompt)],
                        )
                    )
                    await conversation_repo.add_message(
                        ConversationMessage(
                            thread_id=thread.id,
                            role=MessageRole.assistant,
                            content_parts=[
                                MessageContentPart(type=ContentPartType.text, text=artifact.adr_summary),
                                MessageContentPart(type=ContentPartType.capsule_ref, capsule_id=capsule.id, text=capsule.id),
                                MessageContentPart(type=ContentPartType.artifact_ref, artifact_id=artifact.id, text=artifact.id),
                            ],
                        )
                    )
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

    @router.get("/mcp/sessions/{session_id}/tools/list", response_model=SessionToolsListResponse, tags=["mcp"])
    def list_session_tools(session_id: str, context_request_id: str | None = None) -> SessionToolsListResponse:
        try:
            if context_request_id is None:
                profile, request, tools = tool_context_orchestrator.start_context_request(session_id)
                return SessionToolsListResponse(
                    tools=tools,
                    state=profile.status.value,
                    session_id=session_id,
                    context_request_id=request.id,
                    capsule_id=profile.current_capsule_id,
                    clarification_prompt=request.clarification_prompt,
                )
            profile, request, tools = tool_context_orchestrator.list_tools_for_completed_context(
                session_id=session_id,
                context_request_id=context_request_id,
            )
            return SessionToolsListResponse(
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
                ],
                state=profile.status.value,
                session_id=session_id,
                context_request_id=request.id,
                capsule_id=request.capsule_id,
                clarification_prompt=None,
            )
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.post("/mcp/sessions/{session_id}/tools/call", response_model=SessionToolCallResponse, tags=["mcp"])
    async def call_session_tool(session_id: str, payload: ToolCallRequest) -> SessionToolCallResponse:
        try:
            normalized_tool_name = normalize_session_tool_name(payload.tool_name)
            if normalized_tool_name == "getMoreContext":
                context_request_id = payload.arguments.get("context_request_id")
                task_description = payload.arguments.get("task_description")
                if not isinstance(context_request_id, str) or not isinstance(task_description, str):
                    raise ServiceError(
                        "invalid_tool_arguments",
                        "getMoreContext requires context_request_id and task_description string arguments.",
                        400,
                    )
                result, profile, request, usage = await tool_context_orchestrator.complete_context_request(
                    session_id=session_id,
                    context_request_id=context_request_id,
                    task_description=task_description,
                    dangerous_tools_user_response=payload.arguments.get("dangerous_tools_user_response")
                    if isinstance(payload.arguments.get("dangerous_tools_user_response"), str)
                    else None,
                )
                return SessionToolCallResponse(
                    result=result,
                    state=profile.status.value,
                    context_request_id=request.id,
                    capsule_id=request.capsule_id,
                    llm_usage=usage,
                )
            if normalized_tool_name == CAPSULE_LIST_TOOLS_TOOL["name"]:
                result = tool_context_orchestrator.describe_session_capsule_tools(session_id=session_id)
                profile = service.store.session_profiles.get(session_id)
                return SessionToolCallResponse(
                    result=result,
                    state=profile.status.value if profile else "empty",
                    context_request_id=profile.current_context_request_id if profile else None,
                    capsule_id=profile.current_capsule_id if profile else None,
                    llm_usage=None,
                )
            if normalized_tool_name == CAPSULE_CALL_TOOL["name"]:
                target_tool_name = payload.arguments.get("tool_name")
                target_arguments = payload.arguments.get("arguments", {})
                if not isinstance(target_tool_name, str) or not isinstance(target_arguments, dict):
                    raise ServiceError(
                        "invalid_tool_arguments",
                        "capsule.call_tool requires tool_name string and arguments object fields.",
                        400,
                    )
                result = tool_context_orchestrator.call_session_tool(
                    session_id=session_id,
                    tool_name=target_tool_name,
                    arguments=target_arguments,
                )
                profile = service.store.session_profiles[session_id]
                return SessionToolCallResponse(
                    result=result,
                    state=profile.status.value,
                    context_request_id=profile.current_context_request_id,
                    capsule_id=profile.current_capsule_id,
                    llm_usage=None,
                )
            if normalized_tool_name == CONFIRM_TOOL_CALL_TOOL["name"]:
                result = tool_context_orchestrator.confirm_tool_call(session_id=session_id, arguments=payload.arguments)
                profile = service.store.session_profiles[session_id]
                return SessionToolCallResponse(
                    result=result,
                    state=profile.status.value,
                    context_request_id=profile.current_context_request_id,
                    capsule_id=profile.current_capsule_id,
                    llm_usage=None,
                )
            result = tool_context_orchestrator.call_session_tool(
                session_id=session_id,
                tool_name=normalized_tool_name,
                arguments=payload.arguments,
            )
            profile = service.store.session_profiles[session_id]
            return SessionToolCallResponse(
                result=result,
                state=profile.status.value,
                context_request_id=profile.current_context_request_id,
                capsule_id=profile.current_capsule_id,
                llm_usage=None,
            )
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

    @router.get("/api/tool-confirmations", response_model=ToolConfirmationListResponse, tags=["tool-confirmations"])
    def list_tool_confirmations() -> ToolConfirmationListResponse:
        return ToolConfirmationListResponse(items=list(service.store.tool_confirmations.values()))

    @router.get("/api/tool-confirmations/{confirmation_id}", response_model=ToolConfirmationResponse, tags=["tool-confirmations"])
    def get_tool_confirmation(confirmation_id: str) -> ToolConfirmationResponse:
        confirmation = service.store.tool_confirmations.get(confirmation_id)
        if confirmation is None:
            raise not_found("confirmation_not_found", "Tool confirmation request was not found.").to_http_exception()
        return ToolConfirmationResponse(confirmation=confirmation)

    @router.post("/api/tool-confirmations/{confirmation_id}/confirm", response_model=ToolConfirmationResponse, tags=["tool-confirmations"])
    def confirm_tool_confirmation(confirmation_id: str, payload: ToolConfirmationDecisionRequest) -> ToolConfirmationResponse:
        try:
            confirmation = service.tool_confirmation_service.confirm(
                confirmation_id=confirmation_id,
                actor_type=ConfirmationActorType(payload.actor_type),
                actor_id=payload.actor_id,
            )
            service.record_audit(
                event_type=AuditEventType.tool_confirmation_confirmed,
                summary="Confirmed pending dangerous tool call through REST API.",
                capsule_id=confirmation.capsule_id,
                data={"confirmationId": confirmation.id, "toolName": confirmation.tool_name, "status": confirmation.status.value},
            )
            return ToolConfirmationResponse(confirmation=confirmation)
        except ValueError as exc:
            raise bad_request("invalid_actor_type", "actor_type must be user or agent.").to_http_exception() from exc
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.post("/api/tool-confirmations/{confirmation_id}/reject", response_model=ToolConfirmationResponse, tags=["tool-confirmations"])
    def reject_tool_confirmation(confirmation_id: str, payload: ToolConfirmationDecisionRequest) -> ToolConfirmationResponse:
        try:
            confirmation = service.tool_confirmation_service.reject(
                confirmation_id=confirmation_id,
                actor_type=ConfirmationActorType(payload.actor_type),
                actor_id=payload.actor_id,
            )
            service.record_audit(
                event_type=AuditEventType.tool_confirmation_rejected,
                summary="Rejected pending dangerous tool call through REST API.",
                capsule_id=confirmation.capsule_id,
                data={"confirmationId": confirmation.id, "toolName": confirmation.tool_name, "status": confirmation.status.value},
            )
            return ToolConfirmationResponse(confirmation=confirmation)
        except ValueError as exc:
            raise bad_request("invalid_actor_type", "actor_type must be user or agent.").to_http_exception() from exc
        except ServiceError as exc:
            raise exc.to_http_exception() from exc

    @router.get("/api/billing/summary", response_model=BillingResponse, tags=["billing"])
    def billing_summary() -> BillingResponse:
        return BillingResponse(billing=service.get_billing_summary())

    @router.get("/api/mcp-servers", response_model=McpServerListResponse, tags=["mcp-servers"])
    def list_mcp_servers() -> McpServerListResponse:
        return McpServerListResponse(servers=list(service.store.mcp_servers.values()))

    @router.post("/api/mcp-servers/connect-all", response_model=list[McpServerConnectResponse], tags=["mcp-servers"])
    def connect_all_mcp_servers(payload: ConnectAllRequest | None = None) -> list[McpServerConnectResponse]:
        env_overrides = payload.env_overrides if payload else {}
        results: list[McpServerConnectResponse] = []
        for server in service.store.mcp_servers.values():
            service.server_manager.connect(server, env_overrides=env_overrides)
            service.store.mcp_servers[server.catalog_id] = server
            tools_discovered = 0
            if server.connection_state == McpServerConnectionState.connected:
                discovered = service.server_manager.discover_tools(server)
                for tool in discovered:
                    service.store.tool_registry[tool.id] = tool
                tools_discovered = len(discovered)
            results.append(McpServerConnectResponse(server=server, tools_discovered=tools_discovered))
        return results

    @router.get("/api/mcp-servers/{server_id}", response_model=dict, tags=["mcp-servers"])
    def get_mcp_server(server_id: str) -> dict:
        server = service.store.mcp_servers.get(server_id)
        if server is None:
            raise not_found("mcp_server_not_found", f"MCP server '{server_id}' not found.").to_http_exception()
        return {"server": server}

    @router.post("/api/mcp-servers/{server_id}/connect", response_model=dict, tags=["mcp-servers"])
    def connect_mcp_server(server_id: str) -> dict:
        server = service.store.mcp_servers.get(server_id)
        if server is None:
            raise not_found("mcp_server_not_found", f"MCP server '{server_id}' not found.").to_http_exception()
        service.server_manager.connect(server)
        service.store.mcp_servers[server.catalog_id] = server
        if server.connection_state == McpServerConnectionState.connected:
            discovered = service.server_manager.discover_tools(server)
            for tool in discovered:
                service.store.tool_registry[tool.id] = tool
        return {"server": server}

    @router.post("/api/mcp-servers/{server_id}/disconnect", response_model=dict, tags=["mcp-servers"])
    def disconnect_mcp_server(server_id: str) -> dict:
        server = service.store.mcp_servers.get(server_id)
        if server is None:
            raise not_found("mcp_server_not_found", f"MCP server '{server_id}' not found.").to_http_exception()
        service.server_manager.disconnect(server.catalog_id)
        server.connection_state = McpServerConnectionState.disconnected
        server.discovered_tool_ids = []
        server.connection_error = None
        service.store.mcp_servers[server.catalog_id] = server
        return {"server": server}

    @router.get("/api/mcp-servers/{server_id}/tools", response_model=ToolsListResponse, tags=["mcp-servers"])
    def list_mcp_server_tools(server_id: str) -> ToolsListResponse:
        server = service.store.mcp_servers.get(server_id)
        if server is None:
            raise not_found("mcp_server_not_found", f"MCP server '{server_id}' not found.").to_http_exception()
        tools = service.server_manager.discover_tools(server)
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

    @router.post("/api/chat/stream", tags=["chat"])
    async def stream_chat(payload: StreamChatRequest):
        return await streaming.stream_chat(
            prompt=payload.prompt,
            session_id=payload.session_id,
            thread_id=payload.thread_id,
        )

    @router.get("/api/threads", response_model=ThreadListResponse, tags=["threads"])
    async def list_threads() -> ThreadListResponse:
        threads = await conversation_repo.list_threads(workspace_id=default_workspace)
        return ThreadListResponse(threads=threads)

    @router.post("/api/threads", response_model=dict, tags=["threads"])
    async def create_thread(payload: ThreadCreateRequest) -> dict:
        thread = ConversationThread(
            workspace_id=default_workspace,
            organization_id=default_org,
            user_id=default_user,
            agent_id=default_agent,
            title=payload.title,
        )
        await conversation_repo.create_thread(thread)
        return {"thread": thread}

    @router.get("/api/threads/{thread_id}", response_model=ThreadDetailResponse, tags=["threads"])
    async def get_thread(thread_id: str) -> ThreadDetailResponse:
        thread = await conversation_repo.get_thread(thread_id)
        if thread is None:
            raise not_found("thread_not_found", "Conversation thread not found.").to_http_exception()
        messages = await conversation_repo.list_messages(thread_id)
        return ThreadDetailResponse(thread=thread, messages=messages)

    @router.patch("/api/threads/{thread_id}", response_model=dict, tags=["threads"])
    async def update_thread(thread_id: str, payload: ThreadUpdateRequest) -> dict:
        updates = {k: v for k, v in {"title": payload.title}.items() if v is not None}
        updated = await conversation_repo.update_thread(thread_id, updates)
        if updated is None:
            raise not_found("thread_not_found", "Conversation thread not found.").to_http_exception()
        return {"thread": updated}

    @router.post("/api/threads/{thread_id}/messages", response_model=MessageResponse, tags=["threads"])
    async def create_message(thread_id: str, payload: MessageCreateRequest) -> MessageResponse:
        thread = await conversation_repo.get_thread(thread_id)
        if thread is None:
            raise not_found("thread_not_found", "Conversation thread not found.").to_http_exception()
        message = ConversationMessage(
            thread_id=thread_id,
            role=MessageRole(payload.role),
            content_parts=[MessageContentPart(type=ContentPartType.text, text=payload.text)],
        )
        await conversation_repo.add_message(message)
        return MessageResponse(message=message)

    @router.delete("/api/threads/{thread_id}", response_model=dict, tags=["threads"])
    async def delete_thread(thread_id: str) -> dict:
        success = await conversation_repo.delete_thread(thread_id)
        if not success:
            raise not_found("thread_not_found", "Conversation thread not found.").to_http_exception()
        return {"status": "archived", "thread_id": thread_id}

    @router.delete("/api/threads/{thread_id}/messages/{message_id}", response_model=dict, tags=["threads"])
    async def delete_message(thread_id: str, message_id: str) -> dict:
        thread = await conversation_repo.get_thread(thread_id)
        if thread is None:
            raise not_found("thread_not_found", "Conversation thread not found.").to_http_exception()
        success = await conversation_repo.delete_message(message_id)
        if not success:
            raise not_found("message_not_found", "Conversation message not found.").to_http_exception()
        return {"status": "deleted", "message_id": message_id}

    return router


def mount_router(app: FastAPI, app_state: AppState, mcp_http_handler: McpHttpHandler) -> None:
    app.include_router(create_router(app_state))
    app.include_router(create_mcp_http_router(mcp_http_handler))
