from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.domain.models import PolicyMode, Tool, ToolMutability, ToolRiskLevel
from smart_mcp_control_plane.main import create_app
from smart_mcp_control_plane.services.bootstrap import build_app_state
from smart_mcp_control_plane.services.errors import bad_request
from smart_mcp_control_plane.services.llm_client import (
    LLMDangerousToolAccessResponse,
    LLMDangerousToolAccessResult,
    LLMToolContextResponse,
    LLMToolContextResult,
    LLMUsage,
)


SESSION_CONTROL_TOOL_NAMES = [
    "getMoreContext",
    "capsule.list_tools",
    "capsulelist_tools",
    "capsule_list_tools",
    "capsule__list_tool",
    "capsule.call_tool",
    "capsulecall_tool",
    "smartmcp.confirm_tool_call",
    "smartmcpconfirm_tool_call",
    "smartmcp_confirm_tool_call",
]


class FakeLLMClient:
    provider = "fake"
    model = "fake-tool-context"

    async def classify_tool_context(self, *, session_id, context_request_id, task_description, available_providers, available_tools):
        result = LLMToolContextResult(
            intent="architecture_planning",
            workload_type="saas_web_app",
            cloud_provider="digital-ocean",
            provider_confidence=0.94,
            provider_reasoning_summary="The prompt explicitly targets DigitalOcean.",
            selected_tool_names=[
                "planning.generate_architecture",
                "iac.generate_terraform",
                "cost.estimate_monthly",
                "security.review_plan",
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

    async def classify_dangerous_tool_access(self, *, session_id, context_request_id, task_description, requested_tool_names, user_response):
        result = LLMDangerousToolAccessResult(
            approved="approve" in user_response.lower() or "yes" in user_response.lower(),
            confidence=0.92,
            reasoning_summary="Fake verifier classified dangerous tool access approval.",
        )
        return LLMDangerousToolAccessResponse(
            result=result,
            raw_response=result.model_dump_json(),
            request_prompt="fake access prompt",
            usage=LLMUsage(input_tokens=3, output_tokens=4, total_tokens=7),
            provider=self.provider,
            model=self.model,
            latency_ms=2,
        )


class InvalidLLMClient(FakeLLMClient):
    async def classify_tool_context(self, *, session_id, context_request_id, task_description, available_providers, available_tools):
        raise bad_request("llm_invalid_response", "LLM response was not valid tool context JSON.")


class DangerousToolLLMClient(FakeLLMClient):
    async def classify_tool_context(self, *, session_id, context_request_id, task_description, available_providers, available_tools):
        result = LLMToolContextResult(
            intent="architecture_planning",
            workload_type="droplet",
            cloud_provider="digital-ocean",
            provider_confidence=0.96,
            provider_reasoning_summary="The prompt explicitly targets DigitalOcean Droplets.",
            selected_tool_names=["planning.generate_architecture", "digitalocean.droplets.create"],
            dangerous_tool_access_required=True,
            requested_dangerous_tool_names=["digitalocean.droplets.create"],
            dangerous_tool_access_prompt="Do you approve exposing digitalocean.droplets.create for this session?",
            confidence=0.93,
            reasoning_summary="Creating a droplet requires a mutate tool.",
        )
        return LLMToolContextResponse(
            result=result,
            raw_response=result.model_dump_json(),
            request_prompt="dangerous prompt",
            usage=LLMUsage(input_tokens=13, output_tokens=17, total_tokens=30),
            provider=self.provider,
            model=self.model,
            latency_ms=4,
        )


def _add_digitalocean_create_tool(app_state):
    app_state.service.store.tool_registry["digitalocean.droplets.create"] = Tool(
        id="digitalocean.droplets.create",
        name="digitalocean.droplets.create",
        description="Create a DigitalOcean Droplet.",
        provider="digital-ocean",
        category="droplets",
        risk_level=ToolRiskLevel.l4,
        required_permissions=["digitalocean:write"],
        mutability=ToolMutability.mutate,
        supported_modes=[PolicyMode.plan_only, PolicyMode.review_first],
        tags=["digital-ocean", "droplet", "create", "dangerous"],
    )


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
    assert [tool["name"] for tool in payload["tools"]] == SESSION_CONTROL_TOOL_NAMES


def test_get_more_context_creates_capsule_and_records_llm_interaction(llm_client):
    start = llm_client.get("/mcp/sessions/session-2/tools/list").json()
    response = llm_client.post(
        "/mcp/sessions/session-2/tools/call",
        json={
                "tool_name": "getMoreContext",
                "arguments": {
                    "context_request_id": start["context_request_id"],
                    "task_description": "Plan a FastAPI SaaS application on DigitalOcean under 300 USD/month.",
                },
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "capsule_ready"
    assert payload["capsule_id"]
    assert payload["llm_usage"] == {"input_tokens": 11, "output_tokens": 22, "total_tokens": 33}
    assert payload["result"]["data"]["artifactId"]

    app_state = llm_client.app.state.app_state
    assert len(app_state.service.store.llm_interactions) == 1
    assert len(app_state.service.store.artifacts) == 1
    interaction = next(iter(app_state.service.store.llm_interactions.values()))
    assert interaction.status == "ok"
    assert interaction.total_tokens == 33
    artifact = next(iter(app_state.service.store.artifacts.values()))
    assert artifact.capsule_id == payload["capsule_id"]

    capsule = app_state.service.store.capsules[payload["capsule_id"]]
    assert capsule.intent.cloud_provider == "digital-ocean"
    selected_names = [app_state.service.store.tool_registry[tool_id].name for tool_id in capsule.selected_tool_ids]
    hidden_names = [hidden.name for hidden in capsule.hidden_tools]
    gated_names = [gated.name for gated in capsule.gated_tools]
    assert "planning.generate_architecture" in selected_names
    assert "cost.estimate_monthly" in selected_names
    assert "security.review_plan" in selected_names
    assert "aws.apply_terraform" not in selected_names
    assert "aws.apply_terraform" not in hidden_names
    assert "aws.apply_terraform" in gated_names


def test_get_more_context_requests_user_approval_before_exposing_dangerous_tools():
    app_state = build_app_state(llm_client=DangerousToolLLMClient())
    _add_digitalocean_create_tool(app_state)
    with TestClient(create_app(app_state=app_state)) as client:
        start = client.get("/mcp/sessions/session-dangerous-request/tools/list").json()
        response = client.post(
            "/mcp/sessions/session-dangerous-request/tools/call",
            json={
                "tool_name": "getMoreContext",
                "arguments": {
                    "context_request_id": start["context_request_id"],
                    "task_description": "Create a DigitalOcean Droplet.",
                },
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "awaiting_context"
    assert payload["capsule_id"] is None
    assert payload["result"]["status"] == "dangerous_tool_access_required"
    assert payload["result"]["data"]["requestedToolNames"] == ["digitalocean.droplets.create"]
    assert payload["result"]["data"]["nextArguments"]["dangerous_tools_user_response"]


def test_missing_dangerous_provider_tool_returns_explicit_gap():
    app_state = build_app_state(llm_client=DangerousToolLLMClient())
    with TestClient(create_app(app_state=app_state)) as client:
        start = client.get("/mcp/sessions/session-dangerous-gap/tools/list").json()
        response = client.post(
            "/mcp/sessions/session-dangerous-gap/tools/call",
            json={
                "tool_name": "getMoreContext",
                "arguments": {
                    "context_request_id": start["context_request_id"],
                    "task_description": "Create a DigitalOcean Droplet.",
                },
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "awaiting_context"
    assert payload["capsule_id"] is None
    assert payload["result"]["status"] == "dangerous_tool_gap"
    assert payload["result"]["data"]["cloudProvider"] == "digital-ocean"
    assert payload["result"]["data"]["missingProviderToolGap"] is True
    assert payload["result"]["data"]["requestedToolNames"] == ["digitalocean.droplets.create"]


def test_positive_llm_verified_user_approval_exposes_dangerous_tool_as_gated():
    app_state = build_app_state(llm_client=DangerousToolLLMClient())
    _add_digitalocean_create_tool(app_state)
    with TestClient(create_app(app_state=app_state)) as client:
        start = client.get("/mcp/sessions/session-dangerous-approved/tools/list").json()
        response = client.post(
            "/mcp/sessions/session-dangerous-approved/tools/call",
            json={
                "tool_name": "getMoreContext",
                "arguments": {
                    "context_request_id": start["context_request_id"],
                    "task_description": "Create a DigitalOcean Droplet.",
                    "dangerous_tools_user_response": "Yes, I approve exposing digitalocean.droplets.create for this session.",
                },
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "capsule_ready"
    assert payload["capsule_id"]
    assert payload["result"]["status"] == "ok"

    capsule = app_state.service.store.capsules[payload["capsule_id"]]
    gated_names = [gated.name for gated in capsule.gated_tools]
    assert "digitalocean.droplets.create" in gated_names
    assert len(app_state.service.store.llm_interactions) == 2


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
    assert "aws.apply_terraform" in tool_names


def test_invalid_provider_from_llm_is_rejected():
    class BadProviderLLMClient(FakeLLMClient):
        async def classify_tool_context(self, *, session_id, context_request_id, task_description, available_providers, available_tools):
            result = LLMToolContextResult(
                intent="architecture_planning",
                workload_type="saas_web_app",
                cloud_provider="unknown-provider",
                selected_tool_names=["planning.generate_architecture"],
                confidence=0.8,
                reasoning_summary="invalid provider",
            )
            return LLMToolContextResponse(
                result=result,
                raw_response=result.model_dump_json(),
                request_prompt="bad provider",
                usage=LLMUsage(input_tokens=1, output_tokens=1, total_tokens=2),
                provider=self.provider,
                model=self.model,
                latency_ms=1,
            )

    app_state = build_app_state(llm_client=BadProviderLLMClient())
    with TestClient(create_app(app_state=app_state)) as client:
        start = client.get("/mcp/sessions/session-bad-provider/tools/list").json()
        response = client.post(
            "/mcp/sessions/session-bad-provider/tools/call",
            json={
                "tool_name": "getMoreContext",
                "arguments": {
                    "context_request_id": start["context_request_id"],
                    "task_description": "Plan a SaaS app.",
                },
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"]["reasonCode"] == "provider_not_available"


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
    assert payload["result"]["summary"] != "Architecture summary unavailable."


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
    assert [tool["name"] for tool in payload["tools"]] == SESSION_CONTROL_TOOL_NAMES


def test_session_bridge_list_tools_returns_capsule_tools(llm_client):
    start = llm_client.get("/mcp/sessions/session-bridge/tools/list").json()
    llm_client.post(
        "/mcp/sessions/session-bridge/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {"context_request_id": start["context_request_id"], "task_description": "Plan a SaaS app."},
        },
    )

    response = llm_client.post(
        "/mcp/sessions/session-bridge/tools/call",
        json={"tool_name": "capsule.list_tools", "arguments": {}},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["result"]["status"] == "ok"
    assert payload["result"]["data"]["state"] == "capsule_ready"
    assert payload["result"]["data"]["hasActiveCapsule"] is True
    tool_names = [tool["name"] for tool in payload["result"]["data"]["tools"]]
    assert "planning.generate_architecture" in tool_names


def test_session_bridge_call_tool_proxies_to_active_capsule(llm_client):
    start = llm_client.get("/mcp/sessions/session-bridge-call/tools/list").json()
    llm_client.post(
        "/mcp/sessions/session-bridge-call/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {"context_request_id": start["context_request_id"], "task_description": "Plan a SaaS app."},
        },
    )

    response = llm_client.post(
        "/mcp/sessions/session-bridge-call/tools/call",
        json={
            "tool_name": "capsule.call_tool",
            "arguments": {"tool_name": "cost.estimate_monthly", "arguments": {}},
        },
    )

    assert response.status_code == 200
    assert response.json()["result"]["status"] == "ok"
    assert response.json()["result"]["policy_decision"] == "allowed"
    assert response.json()["result"]["summary"] == "Generated monthly cost estimate."


def test_session_security_tool_uses_generated_artifact(llm_client):
    start = llm_client.get("/mcp/sessions/session-security/tools/list").json()
    llm_client.post(
        "/mcp/sessions/session-security/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {"context_request_id": start["context_request_id"], "task_description": "Plan a SaaS app with a public endpoint."},
        },
    )

    response = llm_client.post(
        "/mcp/sessions/session-security/tools/call",
        json={"tool_name": "security.review_plan", "arguments": {}},
    )

    assert response.status_code == 200
    assert response.json()["result"]["status"] == "ok"
    assert response.json()["result"]["summary"].startswith("Produced ")


def test_session_bridge_list_tools_pending_response_is_explicit(llm_client):
    start = llm_client.get("/mcp/sessions/session-pending/tools/list").json()

    response = llm_client.post(
        "/mcp/sessions/session-pending/tools/call",
        json={"tool_name": "capsule.list_tools", "arguments": {}},
    )

    assert response.status_code == 200
    payload = response.json()["result"]
    assert payload["data"]["hasActiveCapsule"] is False
    assert payload["data"]["nextTool"] == "getMoreContext"
    assert payload["data"]["nextArguments"]["context_request_id"] == start["context_request_id"]


def test_session_alias_names_work_for_bridge_tools(llm_client):
    start = llm_client.get("/mcp/sessions/session-alias/tools/list").json()

    pending = llm_client.post(
        "/mcp/sessions/session-alias/tools/call",
        json={"tool_name": "capsulelist_tools", "arguments": {}},
    )

    assert pending.status_code == 200
    assert pending.json()["result"]["data"]["nextArguments"]["context_request_id"] == start["context_request_id"]

    llm_client.post(
        "/mcp/sessions/session-alias/tools/call",
        json={
            "tool_name": "getMoreContext",
            "arguments": {"context_request_id": start["context_request_id"], "task_description": "Plan a SaaS app."},
        },
    )

    response = llm_client.post(
        "/mcp/sessions/session-alias/tools/call",
        json={
            "tool_name": "capsulecall_tool",
            "arguments": {"tool_name": "cost.estimate_monthly", "arguments": {}},
        },
    )

    assert response.status_code == 200
    assert response.json()["result"]["summary"] == "Generated monthly cost estimate."


def test_session_additional_legacy_list_aliases_work(llm_client):
    start = llm_client.get("/mcp/sessions/session-alias-extra/tools/list").json()

    for alias in ["capsule_list_tools", "capsule__list_tool"]:
        response = llm_client.post(
            "/mcp/sessions/session-alias-extra/tools/call",
            json={"tool_name": alias, "arguments": {}},
        )

        assert response.status_code == 200
        payload = response.json()["result"]
        assert payload["data"]["nextTool"] == "getMoreContext"
        assert payload["data"]["nextArguments"]["context_request_id"] == start["context_request_id"]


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


def test_missing_openrouter_key_does_not_break_startup_and_uses_static_fallback(monkeypatch):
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

        assert response.status_code == 200
        payload = response.json()
        assert payload["state"] == "capsule_ready"
        assert payload["llm_usage"] == {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        assert "static plan-only context classification" in payload["result"]["warnings"][0]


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
