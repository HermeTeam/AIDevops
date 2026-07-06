from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta
from typing import Any, AsyncGenerator
from uuid import uuid4

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.domain.models import (
    AuditEventType,
    SessionToolContextStatus,
    Tool,
    ToolCapsule,
    utc_now,
)
from smart_mcp_control_plane.services.control_plane import ControlPlaneService
from smart_mcp_control_plane.services.errors import ServiceError
from smart_mcp_control_plane.services.store import InMemoryStore
from smart_mcp_control_plane.services.tool_context_orchestrator import (
    CAPSULE_CALL_TOOL,
    CAPSULE_LIST_TOOLS_TOOL,
    CONFIRM_TOOL_CALL_TOOL,
    SESSION_CONTROL_TOOLS,
    ToolContextOrchestrator,
    normalize_session_tool_name,
)

logger = logging.getLogger(__name__)

MCP_SSE_KEEPALIVE_SECONDS = 30
MCP_SSE_ENDPOINT = "/mcp"


class McpHttpHandler:
    PROTOCOL_VERSION = "2025-06-18"
    SERVER_NAME = "smart-mcp-control-plane"
    SERVER_VERSION = "0.2.0"

    def __init__(
        self,
        *,
        orchestrator: ToolContextOrchestrator,
        store: InMemoryStore,
        service: ControlPlaneService,
        strict_init: bool | None = None,
        session_ttl_minutes: int | None = None,
        idle_ttl_minutes: int | None = None,
    ) -> None:
        self.orchestrator = orchestrator
        self.store = store
        self.service = service
        self.strict_init = settings.mcp_strict_init if strict_init is None else strict_init
        self.session_ttl_minutes = settings.mcp_session_ttl_minutes if session_ttl_minutes is None else session_ttl_minutes
        self.idle_ttl_minutes = settings.mcp_idle_ttl_minutes if idle_ttl_minutes is None else idle_ttl_minutes
        self._initialized_sessions: set[str] = set()
        self._session_locks: dict[str, asyncio.Lock] = {}
        self._session_created_at: dict[str, Any] = {}
        self._session_last_active: dict[str, Any] = {}

    @staticmethod
    def _redact_value(value: Any) -> Any:
        if isinstance(value, dict):
            redacted: dict[str, Any] = {}
            for key, nested in value.items():
                key_lower = key.lower()
                if any(token in key_lower for token in ("secret", "token", "password", "key", "credential", "authorization")):
                    redacted[key] = "[REDACTED]"
                else:
                    redacted[key] = McpHttpHandler._redact_value(nested)
            return redacted
        if isinstance(value, list):
            return [McpHttpHandler._redact_value(item) for item in value]
        return value

    @staticmethod
    def _loggable_json(value: Any) -> Any:
        try:
            return McpHttpHandler._redact_value(value)
        except Exception:
            return "[UNSERIALIZABLE]"

    def _log_request_received(self, *, method: str, request_id: Any, session_id: str | None, params: dict[str, Any]) -> None:
        if not settings.request_logging_enabled:
            return
        logger.info(
            "MCP request received: method=%s request_id=%s session_id=%s params=%s",
            method,
            request_id,
            session_id,
            self._loggable_json(params),
        )

    def _log_request_result(self, *, method: str, request_id: Any, session_id: str | None, result: dict[str, Any] | None, status_code: int) -> None:
        if not settings.request_logging_enabled:
            return
        logger.info(
            "MCP request completed: method=%s request_id=%s session_id=%s status_code=%s result=%s",
            method,
            request_id,
            session_id,
            status_code,
            self._loggable_json(result),
        )

    def _log_request_error(self, *, method: str, request_id: Any, session_id: str | None, status_code: int, error: dict[str, Any]) -> None:
        if not settings.request_logging_enabled:
            return
        logger.warning(
            "MCP request failed: method=%s request_id=%s session_id=%s status_code=%s error=%s",
            method,
            request_id,
            session_id,
            status_code,
            self._loggable_json(error),
        )

    async def handle_post(self, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, Any] | None, dict[str, str]]:
        content_type = headers.get("content-type", "")
        if not content_type.lower().startswith("application/json"):
            return 400, self._jsonrpc_error(None, -32600, "Content-Type must be application/json."), {}

        accept = headers.get("accept", "")
        if accept and all(token not in accept for token in ("application/json", "text/event-stream", "*/*")):
            return 406, self._jsonrpc_error(None, -32600, "Accept must allow application/json or text/event-stream."), {}

        if body.get("jsonrpc") != "2.0" or not isinstance(body.get("method"), str):
            return 400, self._jsonrpc_error(body.get("id"), -32600, "Invalid JSON-RPC 2.0 envelope."), {}

        method = body["method"]
        request_id = body.get("id")
        params = body.get("params") or {}
        if not isinstance(params, dict):
            return 400, self._jsonrpc_error(request_id, -32602, "Invalid params. Expected an object."), {}

        session_id = self._extract_session_id(headers)
        self._log_request_received(method=method, request_id=request_id, session_id=session_id, params=params)

        if method == "initialize":
            result, response_headers = self._handle_initialize()
            payload = self._jsonrpc_result(request_id, result)
            self._log_request_result(method=method, request_id=request_id, session_id=session_id, result=payload, status_code=200)
            return 200, payload, response_headers

        if method == "ping":
            payload = self._jsonrpc_result(request_id, {})
            self._log_request_result(method=method, request_id=request_id, session_id=session_id, result=payload, status_code=200)
            return 200, payload, {}

        if not session_id:
            error = self._jsonrpc_error(request_id, -32600, "Mcp-Session-Id header is required.")
            self._log_request_error(method=method, request_id=request_id, session_id=session_id, status_code=400, error=error)
            return 400, error, {}

        if not self._session_exists(session_id):
            if method == "tools/call" and params.get("name") == "getMoreContext":
                self._recover_stale_session(session_id)
            else:
                error = self._jsonrpc_error(request_id, -32004, "Session not found.")
                self._log_request_error(method=method, request_id=request_id, session_id=session_id, status_code=404, error=error)
                return 404, error, {}

        if method == "notifications/initialized":
            self._initialized_sessions.add(session_id)
            self._session_last_active[session_id] = utc_now()
            self._log_request_result(method=method, request_id=request_id, session_id=session_id, result=None, status_code=202)
            return 202, None, {}

        if self.strict_init and session_id not in self._initialized_sessions:
            error = self._jsonrpc_error(request_id, -32600, "Session not initialized. Send notifications/initialized first.")
            self._log_request_error(method=method, request_id=request_id, session_id=session_id, status_code=400, error=error)
            return 400, error, {}

        lock = self._get_session_lock(session_id)
        async with lock:
            self._session_last_active[session_id] = utc_now()
            try:
                if method == "tools/list":
                    result = self._handle_tools_list(session_id)
                elif method == "tools/call":
                    result = await self._handle_tools_call(session_id, params)
                elif method == "completion/complete":
                    result = self._handle_completion(session_id, params)
                elif method == "resources/list":
                    result = {"resources": []}
                elif method == "prompts/list":
                    result = {"prompts": []}
                else:
                    error = self._jsonrpc_error(request_id, -32601, f"Method '{method}' not found.")
                    self._log_request_error(method=method, request_id=request_id, session_id=session_id, status_code=200, error=error)
                    return 200, error, {}
            except ServiceError as exc:
                if exc.status_code == 404 and exc.reason_code in {"capsule_not_found", "tool_context_required"}:
                    error = self._jsonrpc_error(request_id, -32004, exc.message, {"reasonCode": exc.reason_code})
                    self._log_request_error(method=method, request_id=request_id, session_id=session_id, status_code=404, error=error)
                    return 404, error, {}
                code, message = self._service_error_to_jsonrpc(exc)
                error = self._jsonrpc_error(request_id, code, message, {"reasonCode": exc.reason_code})
                self._log_request_error(method=method, request_id=request_id, session_id=session_id, status_code=200, error=error)
                return 200, error, {}
            except Exception:
                error = self._jsonrpc_error(request_id, -32603, "Internal error.")
                self._log_request_error(method=method, request_id=request_id, session_id=session_id, status_code=200, error=error)
                return 200, error, {}

        payload = self._jsonrpc_result(request_id, result)
        self._log_request_result(method=method, request_id=request_id, session_id=session_id, result=payload, status_code=200)
        return 200, payload, {}

    async def handle_delete(self, headers: dict[str, str]) -> tuple[int, dict[str, str]]:
        session_id = self._extract_session_id(headers)
        if not session_id:
            return 400, {}
        if not self._session_exists(session_id):
            return 404, {}

        lock = self._get_session_lock(session_id)
        async with lock:
            profile = self.store.session_profiles.get(session_id)
            self.service.record_audit(
                AuditEventType.session_terminated,
                summary="Client terminated MCP HTTP session.",
                data={
                    "sessionId": session_id,
                    "reason": "client_delete",
                    "hadCapsule": bool(profile and profile.current_capsule_id),
                    "hadContextRequest": bool(profile and profile.current_context_request_id),
                },
                capsule_id=profile.current_capsule_id if profile else None,
            )
            self._destroy_session(session_id)
        return 200, {}

    async def handle_get(self, headers: dict[str, str]) -> tuple[int, dict[str, str], AsyncGenerator[bytes, None] | None]:
        # Per MCP Streamable HTTP spec, Mcp-Session-Id is OPTIONAL for GET SSE.
        # If present and invalid, reject; otherwise accept (even without session).
        session_id = self._extract_session_id(headers)
        if session_id and not self._session_exists(session_id):
            return 404, {}, None

        label = session_id or "anonymous"

        async def sse_stream() -> AsyncGenerator[bytes, None]:
            try:
                # Initial SSE endpoint event per MCP Streamable HTTP spec
                yield f"event: endpoint\r\ndata: {MCP_SSE_ENDPOINT}\r\n\r\n".encode("utf-8")
                while True:
                    # Periodic keepalive comment to prevent connection closure
                    yield ":\r\n".encode("utf-8")
                    await asyncio.sleep(MCP_SSE_KEEPALIVE_SECONDS)
            except asyncio.CancelledError:
                logger.debug("SSE stream cancelled for session %s", label)
                yield "event: disconnect\r\ndata: cancelled\r\n\r\n".encode("utf-8")
            except Exception:
                logger.exception("SSE stream error for session %s", label)
            finally:
                if session_id:
                    self._session_last_active[session_id] = utc_now()

        response_headers = {
            "Content-Type": "text/event-stream",
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
        return 200, response_headers, sse_stream()

    async def cleanup_expired_sessions(self) -> int:
        now = utc_now()
        removed = 0
        for session_id in list(self._session_created_at):
            if not self._is_session_expired(session_id, now):
                continue
            lock = self._session_locks.get(session_id)
            if lock is None:
                self._destroy_session(session_id)
                removed += 1
                continue
            if lock.locked():
                continue
            async with lock:
                if self._is_session_expired(session_id, now):
                    self._destroy_session(session_id)
                    removed += 1
        return removed

    def _handle_initialize(self) -> tuple[dict[str, Any], dict[str, str]]:
        session_id = self._create_session()
        result = {
            "protocolVersion": self.PROTOCOL_VERSION,
            "capabilities": {
                "tools": {"listChanged": True},
                "completions": {},
            },
            "serverInfo": {
                "name": self.SERVER_NAME,
                "version": self.SERVER_VERSION,
            },
        }
        return result, {"Mcp-Session-Id": session_id}

    def _handle_tools_list(self, session_id: str) -> dict[str, Any]:
        profile = self.store.session_profiles.get(session_id)
        if profile is None or profile.status == SessionToolContextStatus.empty:
            _, _, tools = self.orchestrator.start_context_request(session_id)
            logger.info(
                "MCP tools/list initialized session context: session_id=%s state=%s tools=%s",
                session_id,
                SessionToolContextStatus.awaiting_context.value,
                [tool["name"] for tool in tools],
            )
            return {"tools": [self._tool_dict_to_mcp(tool) for tool in tools]}

        if profile.status in {SessionToolContextStatus.awaiting_context, SessionToolContextStatus.llm_processing}:
            logger.info(
                "MCP tools/list returned session-control tools: session_id=%s state=%s tools=%s",
                session_id,
                profile.status.value,
                [tool["name"] for tool in SESSION_CONTROL_TOOLS],
            )
            return {"tools": [self._tool_dict_to_mcp(tool) for tool in SESSION_CONTROL_TOOLS]}

        if profile.status == SessionToolContextStatus.capsule_ready:
            capsule = self._get_active_capsule(profile.current_capsule_id)
            if capsule is None:
                _, _, tools = self.orchestrator.start_context_request(session_id)
                logger.info(
                    "MCP tools/list restarted expired or missing capsule: session_id=%s prior_capsule_id=%s state=%s tools=%s",
                    session_id,
                    profile.current_capsule_id,
                    SessionToolContextStatus.awaiting_context.value,
                    [tool["name"] for tool in tools],
                )
                return {"tools": [self._tool_dict_to_mcp(tool) for tool in tools]}
            tools = [self._tool_dict_to_mcp(tool) for tool in SESSION_CONTROL_TOOLS]
            tools.extend(self._tool_to_mcp(tool) for tool in self.service.list_tools(capsule.id))
            logger.info(
                "MCP tools/list returned capsule tools: session_id=%s capsule_id=%s state=%s tools=%s",
                session_id,
                capsule.id,
                profile.status.value,
                [tool["name"] for tool in tools],
            )
            return {"tools": tools}

        _, _, tools = self.orchestrator.start_context_request(session_id)
        logger.info(
            "MCP tools/list fell back to session-control tools: session_id=%s state=%s tools=%s",
            session_id,
            SessionToolContextStatus.awaiting_context.value,
            [tool["name"] for tool in tools],
        )
        return {"tools": [self._tool_dict_to_mcp(tool) for tool in tools]}

    async def _handle_tools_call(self, session_id: str, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str):
            raise ServiceError("invalid_tool_name", "tools/call requires a string tool name.", 400)
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            raise ServiceError("invalid_tool_arguments", "tools/call requires object arguments.", 400)
        original_name = name
        name = normalize_session_tool_name(name)
        logger.info(
            "MCP tools/call received: session_id=%s tool_name=%s normalized_tool_name=%s argument_keys=%s",
            session_id,
            original_name,
            name,
            sorted(arguments.keys()),
        )

        if name == "getMoreContext":
            context_request_id = arguments.get("context_request_id")
            task_description = arguments.get("task_description")
            if not isinstance(context_request_id, str) or not isinstance(task_description, str):
                raise ServiceError(
                    "invalid_tool_arguments",
                    "getMoreContext requires context_request_id and task_description string arguments.",
                    400,
                )
            resolved_context_request_id = self._resolve_context_request_id_for_tool_call(
                session_id=session_id,
                context_request_id=context_request_id,
            )
            logger.info(
                "MCP getMoreContext resolving request id: session_id=%s provided_context_request_id=%s resolved_context_request_id=%s",
                session_id,
                context_request_id,
                resolved_context_request_id,
            )
            result, _, _, usage = await self.orchestrator.complete_context_request(
                session_id=session_id,
                context_request_id=resolved_context_request_id,
                task_description=task_description,
                dangerous_tools_user_response=arguments.get("dangerous_tools_user_response")
                if isinstance(arguments.get("dangerous_tools_user_response"), str)
                else None,
            )
            return self._tool_output_to_mcp_result(result, llm_usage=usage)

        if name == CAPSULE_LIST_TOOLS_TOOL["name"]:
            result = self.orchestrator.describe_session_capsule_tools(session_id=session_id)
            return self._tool_output_to_mcp_result(result)

        if name == CAPSULE_CALL_TOOL["name"]:
            target_tool_name = arguments.get("tool_name")
            target_arguments = arguments.get("arguments", {})
            if not isinstance(target_tool_name, str) or not isinstance(target_arguments, dict):
                raise ServiceError(
                    "invalid_tool_arguments",
                    "capsule.call_tool requires tool_name string and arguments object fields.",
                    400,
                )
            result = self.orchestrator.call_session_tool(
                session_id=session_id,
                tool_name=target_tool_name,
                arguments=target_arguments,
            )
            return self._tool_output_to_mcp_result(result)

        if name == CONFIRM_TOOL_CALL_TOOL["name"]:
            result = self.orchestrator.confirm_tool_call(session_id=session_id, arguments=arguments)
            return self._tool_output_to_mcp_result(result)

        result = self.orchestrator.call_session_tool(session_id=session_id, tool_name=name, arguments=arguments)
        return self._tool_output_to_mcp_result(result)

    def _handle_completion(self, session_id: str, params: dict[str, Any]) -> dict[str, Any]:
        ref = params.get("ref") or {}
        argument = params.get("argument") or {}
        if not isinstance(ref, dict) or not isinstance(argument, dict):
            raise ServiceError("invalid_completion_arguments", "completion/complete requires object ref and argument.", 400)
        tool_name = ref.get("name", "")
        arg_name = argument.get("name", "")
        arg_value = argument.get("value", "")
        if not isinstance(tool_name, str) or not isinstance(arg_name, str) or not isinstance(arg_value, str):
            raise ServiceError("invalid_completion_arguments", "completion/complete requires string name/value fields.", 400)

        if tool_name == "getMoreContext" and arg_name == "context_request_id":
            profile = self.store.session_profiles.get(session_id)
            request_id = profile.current_context_request_id if profile else None
            values = [request_id] if isinstance(request_id, str) and request_id.startswith(arg_value) else []
            return self._completion_result(values)

        profile = self.store.session_profiles.get(session_id)
        if profile is None or profile.status != SessionToolContextStatus.capsule_ready:
            return self._completion_result([])

        capsule = self._get_active_capsule(profile.current_capsule_id)
        if capsule is None:
            return self._completion_result([])

        visible_tools = self.service.list_tools(capsule.id)
        tool = next((item for item in visible_tools if item.name == tool_name), None)
        if tool is None:
            return self._completion_result([])

        candidates = self._completion_candidates(tool, arg_name)
        if arg_value:
            candidates = [candidate for candidate in candidates if candidate.lower().startswith(arg_value.lower())]
        has_more = len(candidates) > 100
        return self._completion_result(candidates[:100], has_more=has_more, total=len(candidates))

    def _completion_candidates(self, tool: Tool, arg_name: str) -> list[str]:
        input_schema = tool.input_schema or {}
        arg_schema = input_schema.get("properties", {}).get(arg_name, {})
        candidates: list[str] = []
        if isinstance(arg_schema.get("enum"), list):
            candidates.extend(str(value) for value in arg_schema["enum"])
        for key in ("oneOf", "anyOf"):
            for variant in arg_schema.get(key, []):
                if isinstance(variant, dict) and isinstance(variant.get("enum"), list):
                    candidates.extend(str(value) for value in variant["enum"])
        if arg_schema.get("type") == "boolean" and not candidates:
            candidates.extend(["true", "false"])
        # Preserve order while removing duplicates.
        seen: set[str] = set()
        return [candidate for candidate in candidates if not (candidate in seen or seen.add(candidate))]

    def _tool_output_to_mcp_result(self, result: Any, *, llm_usage: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = {
            "status": result.status,
            "summary": result.summary,
            "data": result.data,
            "evidence": result.evidence,
            "warnings": result.warnings,
            "policy_decision": result.policy_decision.value,
            "audit_event_id": result.audit_event_id,
        }
        if llm_usage is not None:
            payload["llm_usage"] = llm_usage
        return {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
            "structuredContent": payload,
            "isError": result.status != "ok",
        }

    @staticmethod
    def _tool_to_mcp(tool: Tool) -> dict[str, Any]:
        input_schema = tool.input_schema or {"type": "object", "properties": {}}
        if input_schema.get("type") != "object":
            input_schema = {"type": "object", "properties": {}}
        return {
            "name": tool.name,
            "description": tool.description,
            "inputSchema": input_schema,
            "annotations": {
                "title": tool.name,
                "readOnlyHint": tool.mutability.value == "read",
                "destructiveHint": tool.mutability.value == "mutate",
                "idempotentHint": tool.mutability.value != "mutate",
            },
        }

    @staticmethod
    def _tool_dict_to_mcp(tool_dict: dict[str, Any]) -> dict[str, Any]:
        return {
            "name": tool_dict["name"],
            "description": tool_dict["description"],
            "inputSchema": tool_dict.get("inputSchema", {"type": "object", "properties": {}}),
        }

    @staticmethod
    def _jsonrpc_result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _jsonrpc_error(request_id: Any, code: int, message: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        error = {"code": code, "message": message}
        if data:
            error["data"] = data
        return {"jsonrpc": "2.0", "id": request_id, "error": error}

    @staticmethod
    def _completion_result(values: list[str], *, has_more: bool = False, total: int | None = None) -> dict[str, Any]:
        return {
            "completion": {
                "values": values,
                "hasMore": has_more,
                "total": len(values) if total is None else total,
            }
        }

    def _service_error_to_jsonrpc(self, exc: ServiceError) -> tuple[int, str]:
        mapping = {
            "tool_not_in_capsule": (-32602, "Tool not available in current capsule."),
            "hidden_tool": (-32602, "Tool is hidden by policy."),
            "expired_capsule": (-32000, "Capsule has expired, call tools/list to refresh."),
            "insufficient_balance": (-32001, "Workspace balance depleted."),
            "tool_context_required": (-32002, "Call getMoreContext first."),
            "stale_context_request": (-32003, "Context request is stale, call tools/list to restart."),
            "not_found": (-32602, "Resource not found."),
            "bad_request": (-32602, "Invalid params."),
            "forbidden": (-32000, "Forbidden."),
            "confirmation_not_found": (-32602, "Tool confirmation request was not found."),
            "confirmation_not_confirmed": (-32010, "Tool call confirmation has not been confirmed."),
            "invalid_confirmation_state": (-32010, "Confirmation request is not pending."),
            "confirmation_scope_mismatch": (-32010, "Tool call confirmation does not match this capsule or tool."),
            "confirmation_arguments_mismatch": (-32010, "Tool call arguments differ from the confirmed arguments."),
            "confirmation_already_used": (-32010, "Tool call confirmation has already been used."),
            "tool_call_failed": (-32020, exc.message),
            "server_disconnected": (-32021, exc.message),
        }
        return mapping.get(exc.reason_code, (-32603, exc.message))

    @staticmethod
    def _extract_session_id(headers: dict[str, str]) -> str | None:
        return headers.get("mcp-session-id") or headers.get("Mcp-Session-Id")

    def _create_session(self) -> str:
        session_id = uuid4().hex
        now = utc_now()
        self._session_created_at[session_id] = now
        self._session_last_active[session_id] = now
        return session_id

    def _recover_stale_session(self, session_id: str) -> None:
        logger.warning("Recovering stale MCP HTTP session %s after client reuse.", session_id)
        now = utc_now()
        self._session_created_at[session_id] = now
        self._session_last_active[session_id] = now
        self._initialized_sessions.add(session_id)

    def _resolve_context_request_id_for_tool_call(self, *, session_id: str, context_request_id: str) -> str:
        profile = self.store.session_profiles.get(session_id)
        if profile and profile.current_context_request_id:
            current_request = self.store.tool_context_requests.get(profile.current_context_request_id)
            if (
                current_request is not None
                and current_request.status.name == "awaiting_context"
                and profile.current_context_request_id == context_request_id
            ):
                logger.info(
                    "MCP context_request_id accepted as-is: session_id=%s context_request_id=%s",
                    session_id,
                    context_request_id,
                )
                return context_request_id
            if current_request is not None and current_request.status.name == "awaiting_context":
                logger.warning(
                    "MCP context_request_id remapped to current session request: session_id=%s provided_context_request_id=%s resolved_context_request_id=%s",
                    session_id,
                    context_request_id,
                    profile.current_context_request_id,
                )
                return profile.current_context_request_id

        _, request, _ = self.orchestrator.start_context_request(session_id)
        logger.warning(
            "MCP context_request_id fallback created new request: session_id=%s provided_context_request_id=%s new_context_request_id=%s",
            session_id,
            context_request_id,
            request.id,
        )
        return request.id

    def _session_exists(self, session_id: str) -> bool:
        return session_id in self._session_created_at

    def _get_session_lock(self, session_id: str) -> asyncio.Lock:
        if session_id not in self._session_locks:
            self._session_locks[session_id] = asyncio.Lock()
        return self._session_locks[session_id]

    def _is_session_expired(self, session_id: str, now: Any) -> bool:
        created_at = self._session_created_at.get(session_id)
        last_active = self._session_last_active.get(session_id, created_at)
        if created_at is None:
            return True
        return now - created_at > timedelta(minutes=self.session_ttl_minutes) or now - last_active > timedelta(minutes=self.idle_ttl_minutes)

    def _get_active_capsule(self, capsule_id: str | None) -> ToolCapsule | None:
        if not capsule_id:
            return None
        capsule = self.store.capsules.get(capsule_id)
        if capsule is None:
            return None
        if capsule.expires_at <= utc_now():
            return None
        return capsule

    def _destroy_session(self, session_id: str) -> None:
        profile = self.store.session_profiles.pop(session_id, None)
        if profile:
            if profile.current_capsule_id:
                self.store.capsules.pop(profile.current_capsule_id, None)
            context_request_id = profile.current_context_request_id
            if context_request_id:
                self.store.tool_context_requests.pop(context_request_id, None)
        for request_id, request in list(self.store.tool_context_requests.items()):
            if request.session_id == session_id:
                self.store.tool_context_requests.pop(request_id, None)
        self._initialized_sessions.discard(session_id)
        self._session_created_at.pop(session_id, None)
        self._session_last_active.pop(session_id, None)
        self._session_locks.pop(session_id, None)
