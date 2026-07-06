from __future__ import annotations

import time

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


def test_http_transport_retries_single_do_upstream_reset(monkeypatch):
    attempts = {"count": 0}
    monkeypatch.setattr(time, "sleep", lambda s: None)

    def fake_post(self, url, json, headers):
        attempts["count"] += 1
        request = httpx.Request("POST", url, headers=headers)
        if attempts["count"] == 1:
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
        return httpx.Response(200, request=request, json={"result": {"content": [{"type": "text", "text": "ok"}]}})

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    client = McpClient.http("https://accounts.mcp.digitalocean.com/mcp")
    result = client.call_tool("key-create", {"name": "test"})

    assert attempts["count"] == 2
    assert result["content"][0]["text"] == "ok"


def test_http_transport_retries_with_backoff_then_fails(monkeypatch):
    """Three attempts (initial + 2 retries), all 504, then error propagates."""
    attempts = {"count": 0}
    sleep_calls: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda s: sleep_calls.append(s))

    def fake_post(self, url, json, headers):
        attempts["count"] += 1
        request = httpx.Request("POST", url, headers=headers)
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

    assert attempts["count"] == 3  # initial + 2 retries
    assert sleep_calls == [2.0, 4.0]
    assert "HTTP 504 Gateway Timeout" in str(exc_info.value)


def test_http_transport_persists_mcp_session_id(monkeypatch):
    captured_headers: list[dict[str, str]] = []

    def fake_post(self, url, json, headers):
        captured_headers.append(dict(headers))
        request = httpx.Request("POST", url, headers=headers)
        if len(captured_headers) == 1:
            return httpx.Response(200, request=request, headers={"Mcp-Session-Id": "session-123"}, json={"result": {}})
        return httpx.Response(200, request=request, json={"result": {"content": [{"type": "text", "text": "ok"}]}})

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    client = McpClient.http("https://accounts.mcp.digitalocean.com/mcp")
    client.initialize()
    client.call_tool("key-create", {"name": "test"})

    assert "Mcp-Session-Id" not in captured_headers[0]
    assert captured_headers[1]["Mcp-Session-Id"] == "session-123"
