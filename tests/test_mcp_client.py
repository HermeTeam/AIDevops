from __future__ import annotations

import httpx
import pytest

from smart_mcp_control_plane.services.mcp_client import McpClient, McpClientError


def test_http_transport_reports_upstream_status_errors(monkeypatch):
    def fake_post(self, url, json, headers):
        request = httpx.Request("POST", url)
        response = httpx.Response(
            504,
            request=request,
            headers={
                "x-do-orig-status": "503",
                "x-do-failure-code": "UC",
                "x-do-failure-msg": "upstream_reset_before_response_started{connection_termination}",
            },
            text="gateway timeout",
        )
        raise httpx.HTTPStatusError("Server error", request=request, response=response)

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    client = McpClient.http("https://accounts.mcp.digitalocean.com/mcp")
    with pytest.raises(McpClientError) as exc_info:
        client.call_tool("key-create", {"name": "test"})

    message = str(exc_info.value)
    assert "HTTP 504 Gateway Timeout" in message
    assert "upstream_status=503" in message
    assert "failure_code=UC" in message
