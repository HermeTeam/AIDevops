from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from smart_mcp_control_plane.main import create_app
from smart_mcp_control_plane.services.aws_onboarding import (
    AwsOnboardingService,
    MockStsClient,
)
from smart_mcp_control_plane.services.bootstrap import build_app_state
from smart_mcp_control_plane.domain.models import (
    AuditEventType,
    CloudAccountStatus,
)


def _make_test_client(*, sts_client: MockStsClient | None = None) -> TestClient:
    """Build a test FastAPI app with a controlled AWS onboarding service."""
    mock_sts = sts_client or MockStsClient()
    aws_svc = AwsOnboardingService(sts_client=mock_sts)
    app_state = build_app_state(aws_onboarding=aws_svc)
    app = create_app(app_state=app_state)
    return TestClient(app)


class TestAwsOnboardViaAssumeRole:
    """Tests for the POST /api/cloud-accounts/aws/onboard endpoint."""

    def test_onboard_creates_connected_account(self):
        client = _make_test_client()
        response = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "prod-account",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-abc123",
            "region": "us-east-1",
        })

        assert response.status_code == 200
        payload = response.json()["cloud_account"]
        assert payload["provider"] == "aws"
        assert payload["account_name"] == "prod-account"
        assert payload["status"] == "connected_read_only"
        assert payload["role_arn"] == "arn:aws:iam::123456789012:role/AIDevOpsReadOnly"
        assert payload["region"] == "us-east-1"
        assert payload["account_id"] == "123456789012"
        assert payload["onboarding_mode"] == "assume_role"
        assert payload["credentials_expire_at"] is not None
        assert payload["external_id"] == "ext-abc123"

    def test_onboard_applies_default_region(self):
        client = _make_test_client()
        response = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "default-region-account",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-abc123",
        })

        assert response.status_code == 200
        assert response.json()["cloud_account"]["region"] == "us-east-1"

    def test_onboard_custom_session_name(self):
        client = _make_test_client()
        response = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "custom-session",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-custom",
            "region": "eu-west-1",
            "session_name": "my-custom-session",
        })

        assert response.status_code == 200
        assert response.json()["cloud_account"]["session_name"] == "my-custom-session"

    def test_onboard_rejects_invalid_role_arn(self):
        client = _make_test_client()
        response = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "bad-arn",
            "role_arn": "not-a-valid-arn",
            "external_id": "ext-abc123",
            "region": "us-east-1",
        })

        assert response.status_code == 400
        assert "aws_onboard_failed" in response.json()["detail"]["reasonCode"]

    def test_onboard_rejects_missing_external_id(self):
        client = _make_test_client()
        response = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "no-ext-id",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "",
            "region": "us-east-1",
        })

        assert response.status_code == 400

    def test_onboard_fails_when_sts_access_denied(self):
        sts = MockStsClient(should_fail=True)
        client = _make_test_client(sts_client=sts)
        response = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "denied-account",
            "role_arn": "arn:aws:iam::123456789012:role/DeniedRole",
            "external_id": "ext-denied",
            "region": "us-east-1",
        })

        assert response.status_code == 400

    def test_onboard_audit_events_created(self):
        client = _make_test_client()
        client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "audit-test",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-audit",
            "region": "us-east-1",
        })

        audit_response = client.get("/api/audit-events")
        items = audit_response.json()["items"]
        event_types = {item["event_type"] for item in items}
        assert "cloud_account_connected" in event_types
        assert "aws_session_obtained" in event_types

    def test_onboard_credentials_expiry_set(self):
        client = _make_test_client()
        response = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "expiry-test",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-expiry",
            "region": "us-east-1",
        })

        cloud_account = response.json()["cloud_account"]
        expire_at = cloud_account["credentials_expire_at"]
        assert expire_at is not None
        expire_dt = datetime.fromisoformat(expire_at)
        now = datetime.now(UTC)
        assert expire_dt > now
        assert (expire_dt - now).total_seconds() < 3700


class TestAwsDisconnectReconnect:
    """Tests for disconnect and reconnect lifecycle."""

    def test_disconnect_discards_credentials(self):
        client = _make_test_client()
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "disc-test",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-disc",
            "region": "us-east-1",
        })
        account_id = onboard.json()["cloud_account"]["id"]

        disconnect = client.post(f"/api/cloud-accounts/{account_id}/disconnect")
        assert disconnect.status_code == 200
        payload = disconnect.json()
        assert payload["cloud_account"]["status"] == "disconnected"
        assert payload["message"]  # non-empty message

    def test_disconnect_creates_audit_event(self):
        client = _make_test_client()
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "audit-disc",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-audit-disc",
            "region": "us-east-1",
        })
        account_id = onboard.json()["cloud_account"]["id"]
        client.post(f"/api/cloud-accounts/{account_id}/disconnect")

        audit = client.get("/api/audit-events")
        event_types = {item["event_type"] for item in audit.json()["items"]}
        assert "aws_account_disconnected" in event_types

    def test_reconnect_restores_connection(self):
        client = _make_test_client()
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "reconnect-me",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-reconnect",
            "region": "us-east-1",
        })
        account_id = onboard.json()["cloud_account"]["id"]

        client.post(f"/api/cloud-accounts/{account_id}/disconnect")
        reconnect = client.post(f"/api/cloud-accounts/{account_id}/reconnect")

        assert reconnect.status_code == 200
        assert reconnect.json()["cloud_account"]["status"] == "connected_read_only"
        assert reconnect.json()["cloud_account"]["credentials_expire_at"] is not None

    def test_reconnect_audit_events(self):
        client = _make_test_client()
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "audit-reconnect",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-reconnect-audit",
            "region": "us-east-1",
        })
        account_id = onboard.json()["cloud_account"]["id"]
        client.post(f"/api/cloud-accounts/{account_id}/disconnect")
        client.post(f"/api/cloud-accounts/{account_id}/reconnect")

        audit = client.get("/api/audit-events")
        event_types = {item["event_type"] for item in audit.json()["items"]}
        assert "aws_account_reconnected" in event_types

    def test_reconnect_fails_when_sts_denied(self):
        sts = MockStsClient()
        client = _make_test_client(sts_client=sts)
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "reconnect-fail",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-reconnect-fail",
            "region": "us-east-1",
        })
        account_id = onboard.json()["cloud_account"]["id"]

        client.post(f"/api/cloud-accounts/{account_id}/disconnect")
        sts.should_fail = True
        reconnect = client.post(f"/api/cloud-accounts/{account_id}/reconnect")

        assert reconnect.status_code == 400


class TestAwsHealthCheck:
    """Tests for the GET /api/cloud-accounts/{account_id}/health endpoint."""

    def test_health_returns_structure(self):
        client = _make_test_client()
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "health-test",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-health",
            "region": "us-east-1",
        })
        account_id = onboard.json()["cloud_account"]["id"]

        response = client.get(f"/api/cloud-accounts/{account_id}/health")
        assert response.status_code == 200

        health = response.json()["health"]
        assert health["account_name"] == "health-test"
        assert health["connected"] is True
        assert health["credentials_valid"] is True
        assert health["reachable"] is True
        assert health["status"] == "connected_read_only"
        assert "credentials_expire_at" in health

    def test_health_creates_audit_event(self):
        client = _make_test_client()
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "health-audit",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-health-audit",
            "region": "us-east-1",
        })
        account_id = onboard.json()["cloud_account"]["id"]
        client.get(f"/api/cloud-accounts/{account_id}/health")

        audit = client.get("/api/audit-events")
        event_types = {item["event_type"] for item in audit.json()["items"]}
        assert "aws_connection_health_check" in event_types

    def test_health_on_expired_credentials(self):
        expired_time = datetime.now(UTC) - timedelta(hours=1)
        sts = MockStsClient(expiration=expired_time)
        client = _make_test_client(sts_client=sts)
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "expired-health",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-expired",
            "region": "us-east-1",
        })
        account_id = onboard.json()["cloud_account"]["id"]

        response = client.get(f"/api/cloud-accounts/{account_id}/health")
        health = response.json()["health"]
        assert health["credentials_valid"] is False

    def test_health_on_disconnected_account(self):
        client = _make_test_client()
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "disc-health",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-disc-health",
            "region": "us-east-1",
        })
        account_id = onboard.json()["cloud_account"]["id"]
        client.post(f"/api/cloud-accounts/{account_id}/disconnect")

        response = client.get(f"/api/cloud-accounts/{account_id}/health")
        health = response.json()["health"]
        assert health["connected"] is False
        assert health["reachable"] is False

    def test_health_404_for_unknown_account(self):
        client = _make_test_client()
        response = client.get("/api/cloud-accounts/nonexistent-id/health")
        assert response.status_code == 404


class TestAwsGetAccount:
    """Tests for the GET /api/cloud-accounts/{account_id} endpoint."""

    def test_get_account_returns_full_details(self):
        client = _make_test_client()
        onboard = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "detail-test",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-detail",
            "region": "us-west-2",
        })
        account_id = onboard.json()["cloud_account"]["id"]

        response = client.get(f"/api/cloud-accounts/{account_id}")
        assert response.status_code == 200
        acct = response.json()["cloud_account"]
        assert acct["provider"] == "aws"
        assert acct["account_id"] == "123456789012"
        assert acct["region"] == "us-west-2"

    def test_get_account_404_for_unknown(self):
        client = _make_test_client()
        response = client.get("/api/cloud-accounts/nonexistent")
        assert response.status_code == 404


class TestDataNotPersisted:
    """Verify that AWS credentials are not stored in the model's serialized output."""

    def test_cloud_account_response_excludes_sensitive_keys(self):
        client = _make_test_client()
        response = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "no-leak",
            "role_arn": "arn:aws:iam::123456789012:role/AIDevOpsReadOnly",
            "external_id": "ext-no-leak",
            "region": "us-east-1",
        })

        payload = response.json()["cloud_account"]
        # Verify no access keys or secret keys leak in the CloudAccount model
        sensitive_keys = ["access_key_id", "secret_access_key", "session_token", "aws_access_key", "aws_secret_key"]
        for key in sensitive_keys:
            assert key not in payload, f"Sensitive key {key} leaked in CloudAccount response"

    def test_multiple_onboards_do_not_leak_cross_account_credentials(self):
        client = _make_test_client()
        a1 = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "acct-1",
            "role_arn": "arn:aws:iam::111111111111:role/R1",
            "external_id": "ext-1",
            "region": "us-east-1",
        })
        a2 = client.post("/api/cloud-accounts/aws/onboard", json={
            "account_name": "acct-2",
            "role_arn": "arn:aws:iam::222222222222:role/R2",
            "external_id": "ext-2",
            "region": "us-west-2",
        })

        id1 = a1.json()["cloud_account"]["id"]
        id2 = a2.json()["cloud_account"]["id"]

        detail1 = client.get(f"/api/cloud-accounts/{id1}")
        detail2 = client.get(f"/api/cloud-accounts/{id2}")

        assert detail1.json()["cloud_account"]["account_id"] == "111111111111"
        assert detail2.json()["cloud_account"]["account_id"] == "222222222222"


class TestAwsOnboardingServiceDirect:
    """Unit tests for AwsOnboardingService without the HTTP layer."""

    def test_sts_client_assume_role_called_with_correct_params(self):
        sts = MockStsClient()
        svc = AwsOnboardingService(sts_client=sts)

        account = svc.onboard_via_assume_role(
            role_arn="arn:aws:iam::123456789012:role/TestRole",
            external_id="test-ext-id",
            region="eu-west-1",
            account_name="unit-test",
        )

        assert len(sts.assume_role_calls) == 1
        call = sts.assume_role_calls[0]
        assert call["RoleArn"] == "arn:aws:iam::123456789012:role/TestRole"
        assert call["ExternalId"] == "test-ext-id"
        assert "unit-test" in call["RoleSessionName"]
        assert call["DurationSeconds"] == 3600
        assert account.status == CloudAccountStatus.connected_read_only.value
        assert account.account_id == "123456789012"

    def test_validate_connection_calls_get_caller_identity(self):
        sts = MockStsClient()
        svc = AwsOnboardingService(sts_client=sts)
        account = svc.onboard_via_assume_role(
            role_arn="arn:aws:iam::123456789012:role/TestRole",
            external_id="test-ext",
            region="us-east-1",
            account_name="validate-test",
        )

        result = svc.validate_connection(account)
        assert result["valid"] is True
        assert result["account_id"] == "123456789012"
        assert sts.get_caller_identity_calls == 1

    def test_validate_connection_on_disconnected_account(self):
        sts = MockStsClient()
        svc = AwsOnboardingService(sts_client=sts)
        account = svc.onboard_via_assume_role(
            role_arn="arn:aws:iam::123456789012:role/TestRole",
            external_id="test-ext",
            region="us-east-1",
            account_name="disc-val",
        )
        svc.disconnect(account)

        result = svc.validate_connection(account)
        assert result["valid"] is False
        assert "not connected" in result["reason"]

    def test_disconnect_clears_cached_credentials(self):
        sts = MockStsClient()
        svc = AwsOnboardingService(sts_client=sts)
        account = svc.onboard_via_assume_role(
            role_arn="arn:aws:iam::123456789012:role/TestRole",
            external_id="test-ext",
            region="us-east-1",
            account_name="cache-clear",
        )

        assert svc.get_cached_credentials(account.id) is not None
        svc.disconnect(account)
        assert svc.get_cached_credentials(account.id) is None
        assert account.status == CloudAccountStatus.disconnected.value

    def test_reconnect_obtains_new_credentials(self):
        sts = MockStsClient()
        svc = AwsOnboardingService(sts_client=sts)
        account = svc.onboard_via_assume_role(
            role_arn="arn:aws:iam::123456789012:role/TestRole",
            external_id="test-ext",
            region="us-east-1",
            account_name="reconn",
        )
        svc.disconnect(account)
        initial_calls = len(sts.assume_role_calls)

        svc.reconnect(account)
        assert len(sts.assume_role_calls) == initial_calls + 1
        assert account.status == CloudAccountStatus.connected_read_only.value
        assert account.credentials_expire_at is not None
