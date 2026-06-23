from datetime import UTC, datetime, timedelta


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_end_to_end_plan_flow_and_tool_listing(client):
    connect_response = client.post(
        "/api/cloud-accounts/aws/connect",
        json={"account_name": "sandbox-account", "external_id": "ext-123"},
    )
    assert connect_response.status_code == 200
    assert connect_response.json()["cloud_account"]["status"] == "connected_read_only"

    plan_response = client.post(
        "/api/control-plane/plan",
        json={
            "prompt": "Deploy FastAPI + Postgres + Redis + S3 uploads on AWS under $300/month",
            "session_id": "session-1",
        },
    )
    assert plan_response.status_code == 200
    plan_payload = plan_response.json()

    capsule_id = plan_payload["capsule"]["id"]
    artifact = plan_payload["artifact"]
    assert artifact["validation_result"]["status"] == "passed"
    assert artifact["cost_estimate"]["label"] == "estimate_only"
    assert "no apply path" in " ".join(artifact["validation_result"]["checks"]).lower()

    tools_response = client.get(f"/mcp/tools/list/{capsule_id}")
    assert tools_response.status_code == 200
    tool_names = [tool["name"] for tool in tools_response.json()["tools"]]
    assert "iac.generate_terraform" in tool_names
    assert "cost.estimate_monthly" in tool_names
    assert "aws.apply_terraform" in tool_names
    assert "aws.delete_resource" in tool_names


def test_generic_cloud_account_connect_endpoint(client):
    response = client.post(
        "/api/cloud-accounts/connect",
        json={"provider": "digital-ocean", "account_name": "do-sandbox", "external_id": "ext-do-1"},
    )

    assert response.status_code == 200
    assert response.json()["cloud_account"]["provider"] == "digital-ocean"


def test_l5_tool_returns_approval_required_without_execution(client):
    plan_response = client.post(
        "/api/control-plane/plan",
        json={"prompt": "Plan a SaaS web app on AWS", "session_id": "session-hidden"},
    )
    capsule_id = plan_response.json()["capsule"]["id"]

    tool_call = client.post(
        f"/mcp/tools/call/{capsule_id}",
        json={"tool_name": "aws.apply_terraform", "arguments": {}},
    )
    assert tool_call.status_code == 200
    result = tool_call.json()["result"]
    assert result["status"] == "approval_required"
    assert result["policy_decision"] == "approval_required"
    assert result["data"]["toolName"] == "aws.apply_terraform"


def test_expired_capsule_is_blocked(client):
    app_state = client.app.state.app_state
    plan_response = client.post(
        "/api/control-plane/plan",
        json={"prompt": "Plan a SaaS web app on AWS", "session_id": "session-expired"},
    )
    capsule_id = plan_response.json()["capsule"]["id"]
    app_state.service.store.capsules[capsule_id].expires_at = datetime.now(UTC) - timedelta(minutes=1)

    response = client.get(f"/mcp/tools/list/{capsule_id}")
    assert response.status_code == 403
    assert response.json()["detail"]["reasonCode"] == "expired_capsule"


def test_insufficient_balance_blocks_planning_and_tool_calls(client):
    app_state = client.app.state.app_state
    workspace = app_state.service.store.workspaces[app_state.service.default_workspace_id]
    workspace.balance = 0

    blocked_plan = client.post(
        "/api/control-plane/plan",
        json={"prompt": "Plan a SaaS web app on AWS", "session_id": "session-balance"},
    )
    assert blocked_plan.status_code == 403
    assert blocked_plan.json()["detail"]["reasonCode"] == "insufficient_balance"


def test_tool_calls_return_structured_outputs(client):
    plan_response = client.post(
        "/api/control-plane/plan",
        json={"prompt": "Plan a public media upload service on AWS under $250/month", "session_id": "session-tools"},
    )
    payload = plan_response.json()
    capsule_id = payload["capsule"]["id"]
    artifact_id = payload["artifact"]["id"]

    terraform_call = client.post(
        f"/mcp/tools/call/{capsule_id}",
        json={"tool_name": "iac.generate_terraform", "arguments": {}},
    )
    assert terraform_call.status_code == 200
    terraform_payload = terraform_call.json()["result"]
    assert terraform_payload["status"] == "ok"
    assert terraform_payload["policy_decision"] == "allowed"
    assert "terraform" in terraform_payload["data"]

    security_call = client.post(
        f"/mcp/tools/call/{capsule_id}",
        json={"tool_name": "security.review_plan", "arguments": {}},
    )
    assert security_call.status_code == 200
    findings = security_call.json()["result"]["data"]["findings"]
    assert len(findings) >= 1

    approval_call = client.post(
        f"/mcp/tools/call/{capsule_id}",
        json={
            "tool_name": "governance.create_approval",
            "arguments": {"artifactId": artifact_id, "policyReason": "manual_review_requested"},
        },
    )
    assert approval_call.status_code == 200
    assert approval_call.json()["result"]["data"]["status"] == "pending_review"


def test_plan_generates_provider_aware_artifact_for_digitalocean_prompt(client):
    response = client.post(
        "/api/control-plane/plan",
        json={
            "prompt": "Plan a public media upload service on DigitalOcean under $250/month",
            "session_id": "session-do-plan",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["capsule"]["intent"]["cloud_provider"] == "digital-ocean"
    assert 'provider "digital_ocean"' in payload["artifact"]["terraform_hcl"]
    assert "Selected DigitalOcean" in payload["artifact"]["adr_summary"]


def test_audit_stream_records_flow(client):
    client.post(
        "/api/control-plane/plan",
        json={"prompt": "Plan an AI backend on AWS under $500/month", "session_id": "session-audit"},
    )
    audit_response = client.get("/api/audit-events")
    assert audit_response.status_code == 200
    items = audit_response.json()["items"]
    event_types = {item["event_type"] for item in items}
    assert "request_received" in event_types
    assert "capsule_created" in event_types
    assert "artifact_created" in event_types
