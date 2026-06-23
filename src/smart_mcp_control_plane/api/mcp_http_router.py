from __future__ import annotations

import json
from json import JSONDecodeError

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from smart_mcp_control_plane.api.mcp_http_handler import McpHttpHandler
from smart_mcp_control_plane.config import settings


def create_mcp_http_router(handler: McpHttpHandler) -> APIRouter:
    router = APIRouter(tags=["mcp-http"])

    @router.post("/mcp")
    async def mcp_post(request: Request) -> Response:
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > settings.mcp_http_max_body_bytes:
            return Response(status_code=413)

        raw_body = await request.body()
        if len(raw_body) > settings.mcp_http_max_body_bytes:
            return Response(status_code=413)

        try:
            body = json.loads(raw_body or b"{}")
        except JSONDecodeError:
            return JSONResponse(
                status_code=400,
                content=handler._jsonrpc_error(None, -32700, "Invalid JSON payload."),
            )

        status_code, response_body, response_headers = await handler.handle_post(body, dict(request.headers))
        if response_body is None:
            return Response(status_code=status_code, headers=response_headers)
        return JSONResponse(status_code=status_code, content=response_body, headers=response_headers)

    @router.delete("/mcp")
    async def mcp_delete(request: Request) -> Response:
        status_code, response_headers = await handler.handle_delete(dict(request.headers))
        return Response(status_code=status_code, headers=response_headers)

    @router.get("/mcp")
    async def mcp_get(request: Request) -> Response:
        status_code, response_headers, generator = await handler.handle_get(dict(request.headers))
        if generator is None:
            return Response(status_code=status_code, headers=response_headers)
        return StreamingResponse(
            generator,
            status_code=status_code,
            headers=response_headers,
            media_type="text/event-stream",
        )

    @router.options("/mcp")
    async def mcp_options() -> Response:
        # Allow preflight requests for MCP HTTP endpoint
        return Response(
            status_code=200,
            headers={
                "Allow": "POST, GET, DELETE, OPTIONS",
                "Access-Control-Allow-Methods": "POST, GET, DELETE, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, Mcp-Session-Id, Accept, Authorization",
                "Access-Control-Max-Age": "86400",
            },
        )

    return router
