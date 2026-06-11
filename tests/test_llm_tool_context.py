from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.main import create_app
from smart_mcp_control_plane.services.bootstrap import build_app_state
from smart_mcp_control_plane.services.errors import bad_request
from smart_mcp_control_plane.services.llm_client import LLMToolContextResponse, LLMToolContextResult, LLMUsage


class FakeLLMClient:
    provider = "fake"
    model = "fake-tool-context"

    async def classify_tool_context(self, *, session_id, context_request_id, task_description, available_tools):
        result = LLMToolContextResult(
            intent="architecture_planning",
            workload_type="saas_web_app",
            cloud_provider="aws",
            selected_tool_names=[
                "planning.generate_architecture",
                "iac.generate_terraform",
                "cost.estimate_monthly",
                "aws.apply_terraform",
            ],
            confidence=0.91,
            reasoning_summary="Selected planning tools and one dangerous suggestion for policy filtering.",
        )
        return LLMToolContextResponse(
            result=result,
            raw_response=result.model_dump_json(),
            request_prompt="fake prompt",
            usage=LLMUsage(input_tokens=11, output_tokens=22, total_tokens=33),
            provider=self.provider,
            model=self.model,
            latency_ms=3,
        )


class InvalidLLMClient(FakeLLMClient):
    async def classify_tool_context(self, *, session_id, context_request_id, task_description, available_tools):
        raise bad_request("llm_invalid_response", "LLM response was not valid tool context JSON.")


@pytest.fixture
def llm_client() -> Iterator[TestClient]:
    app_state = build_app_state(llm_client=FakeLLMClient())
    with TestClient(create_app(app_state=app_state)) as client:
        yield client


def test_session_tools_list_returns_get_more_context(llm_client):
    response = llm_client.get("/mcp/sessions/session-1/tools/list")

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "awaiting_context"
    assert payload["context_request_id"]
    assert payload["clarification_prompt"]
    assert [tool["name"] for tool in payload["tools"]] == ["getMoreContext"]


def test_get_more_context_creates_capsule_and_records_llm_interaction(llm_client):
    start = llm_client.get("/mcp/sessions/session-2/tools/list").json()
    response = llm_client.post(
        "/mcp/sessions/session-2/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {
                "context_request_id": start["context_request_id"],
                "task_description": "Plan a FastAPI SaaS application on AWS under 300 USD/month.",
            },
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "capsule_ready"
    assert payload["capsule_id"]
    assert payload["llm_usage"] == {"input_tokens": 11, "output_tokens": 22, "total_tokens": 33}

    app_state = llm_client.app.state.app_state
    assert len(app_state.service.store.llm_interactions) == 1
    interaction = next(iter(app_state.service.store.llm_interactions.values()))
    assert interaction.status == "ok"
    assert interaction.total_tokens == 33

    capsule = app_state.service.store.capsules[payload["capsule_id"]]
    selected_names = [app_state.service.store.tool_registry[tool_id].name for tool_id in capsule.selected_tool_ids]
    hidden_names = [hidden.name for hidden in capsule.hidden_tools]
    assert "planning.generate_architecture" in selected_names
    assert "aws.apply_terraform" not in selected_names
    assert "aws.apply_terraform" in hidden_names


def test_completed_context_list_returns_concrete_tools(llm_client):
    start = llm_client.get("/mcp/sessions/session-3/tools/list").json()
    llm_client.post(
        "/mcp/sessions/session-3/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {"context_request_id": start["context_request_id"], "task_description": "Plan a SaaS app."},
        },
    )

    response = llm_client.get(f"/mcp/sessions/session-3/tools/list?context_request_id={start['context_request_id']}")

    assert response.status_code == 200
    tool_names = [tool["name"] for tool in response.json()["tools"]]
    assert "getMoreContext" not in tool_names
    assert "planning.generate_architecture" in tool_names
    assert "aws.apply_terraform" not in tool_names


def test_session_tool_call_proxies_through_active_capsule(llm_client):
    start = llm_client.get("/mcp/sessions/session-3b/tools/list").json()
    llm_client.post(
        "/mcp/sessions/session-3b/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {"context_request_id": start["context_request_id"], "task_description": "Plan a SaaS app."},
        },
    )

    response = llm_client.post(
        "/mcp/sessions/session-3b/tools/call",
        json={"tool_name": "planning.generate_architecture", "arguments": {}},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "capsule_ready"
    assert payload["capsule_id"]
    assert payload["result"]["status"] == "ok"
    assert payload["result"]["policy_decision"] == "allowed"


def test_new_list_after_success_resets_to_context_collection_mode(llm_client):
    start = llm_client.get("/mcp/sessions/session-3c/tools/list").json()
    complete = llm_client.post(
        "/mcp/sessions/session-3c/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {"context_request_id": start["context_request_id"], "task_description": "Plan a SaaS app."},
        },
    ).json()

    reset = llm_client.get("/mcp/sessions/session-3c/tools/list")

    assert complete["state"] == "capsule_ready"
    assert reset.status_code == 200
    payload = reset.json()
    assert payload["state"] == "awaiting_context"
    assert payload["context_request_id"] != start["context_request_id"]
    assert [tool["name"] for tool in payload["tools"]] == ["getMoreContext"]


def test_new_session_list_resets_context_and_stales_previous_request(llm_client):
    first = llm_client.get("/mcp/sessions/session-4/tools/list").json()
    second = llm_client.get("/mcp/sessions/session-4/tools/list").json()

    stale_call = llm_client.post(
        "/mcp/sessions/session-4/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {"context_request_id": first["context_request_id"], "task_description": "Plan a SaaS app."},
        },
    )

    assert first["context_request_id"] != second["context_request_id"]
    assert stale_call.status_code == 400
    assert stale_call.json()["detail"]["reasonCode"] == "stale_context_request"


def test_invalid_llm_response_returns_deterministic_error():
    app_state = build_app_state(llm_client=InvalidLLMClient())
    client = TestClient(create_app(app_state=app_state))
    start = client.get("/mcp/sessions/session-invalid/tools/list").json()

    response = client.post(
        "/mcp/sessions/session-invalid/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {"context_request_id": start["context_request_id"], "task_description": "Plan a SaaS app."},
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reasonCode"] == "llm_invalid_response"
    assert len(app_state.service.store.llm_interactions) == 1
    assert next(iter(app_state.service.store.llm_interactions.values())).status == "failed"


def test_missing_openrouter_key_does_not_break_startup_but_blocks_llm_call(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    with TestClient(create_app()) as client:
        start = client.get("/mcp/sessions/session-openrouter/tools/list")
        assert start.status_code == 200
        response = client.post(
            "/mcp/sessions/session-openrouter/tools/call",
            json={
                "tool_name": "getMoreContext",
                "arguments": {"context_request_id": start.json()["context_request_id"], "task_description": "Plan a SaaS app."},
            },
        )

        assert response.status_code == 503
        assert response.json()["detail"]["reasonCode"] == "llm_unavailable"


def test_session_audit_events_are_recorded_for_llm_flow(llm_client):
    start = llm_client.get("/mcp/sessions/session-audit/tools/list").json()
    llm_client.post(
        "/mcp/sessions/session-audit/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {
                "context_request_id": start["context_request_id"],
                "task_description": "Plan a FastAPI SaaS application on AWS under 300 USD/month.",
            },
        },
    )

    audit_response = llm_client.get("/api/audit-events")

    assert audit_response.status_code == 200
    event_types = {item["event_type"] for item in audit_response.json()["items"]}
    assert "llm_context_requested" in event_types
    assert "llm_request_sent" in event_types
    assert "llm_response_received" in event_types
    assert "llm_usage_recorded" in event_types
    assert "session_capsule_refreshed" in event_types
