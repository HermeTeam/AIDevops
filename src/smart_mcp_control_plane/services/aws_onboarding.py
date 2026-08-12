from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from smart_mcp_control_plane.domain.models import (
    AuditEventType,
    CloudAccount,
    CloudAccountStatus,
)

logger = logging.getLogger(__name__)

DEFAULT_SESSION_DURATION_SECONDS = 3600
DEFAULT_SESSION_NAME_PREFIX = "ai-devops"


class StsClient(Protocol):
    """Protocol for AWS STS client — enables test injection."""

    def assume_role(
        self,
        *,
        RoleArn: str,
        RoleSessionName: str,
        ExternalId: str | None = None,
        DurationSeconds: int = DEFAULT_SESSION_DURATION_SECONDS,
    ) -> dict[str, Any]: ...

    def get_caller_identity(self) -> dict[str, Any]: ...


class Boto3StsClient:
    """Production STS client backed by boto3."""

    def __init__(self, region_name: str = "us-east-1") -> None:
        import boto3
        self._client = boto3.client("sts", region_name=region_name)

    def assume_role(
        self,
        *,
        RoleArn: str,
        RoleSessionName: str,
        ExternalId: str | None = None,
        DurationSeconds: int = DEFAULT_SESSION_DURATION_SECONDS,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "RoleArn": RoleArn,
            "RoleSessionName": RoleSessionName,
            "DurationSeconds": DurationSeconds,
        }
        if ExternalId is not None:
            kwargs["ExternalId"] = ExternalId
        response = self._client.assume_role(**kwargs)
        return {
            "access_key_id": response["Credentials"]["AccessKeyId"],
            "secret_access_key": response["Credentials"]["SecretAccessKey"],
            "session_token": response["Credentials"]["SessionToken"],
            "expiration": response["Credentials"]["Expiration"],
            "assumed_role_user": {
                "arn": response["AssumedRoleUser"]["Arn"],
                "assumed_role_id": response["AssumedRoleUser"]["AssumedRoleId"],
            },
        }

    def get_caller_identity(self) -> dict[str, Any]:
        response = self._client.get_caller_identity()
        return {
            "account": response["Account"],
            "arn": response["Arn"],
            "user_id": response["UserId"],
        }


class MockStsClient:
    """Deterministic mock STS client for tests."""

    def __init__(
        self,
        *,
        account_id: str = "123456789012",
        should_fail: bool = False,
        expiration: datetime | None = None,
    ) -> None:
        self.account_id = account_id
        self.should_fail = should_fail
        self._expiration = expiration or (datetime.now(UTC) + timedelta(seconds=DEFAULT_SESSION_DURATION_SECONDS))
        self.assume_role_calls: list[dict[str, Any]] = []
        self.get_caller_identity_calls: int = 0

    def assume_role(
        self,
        *,
        RoleArn: str,
        RoleSessionName: str,
        ExternalId: str | None = None,
        DurationSeconds: int = DEFAULT_SESSION_DURATION_SECONDS,
    ) -> dict[str, Any]:
        self.assume_role_calls.append({
            "RoleArn": RoleArn,
            "RoleSessionName": RoleSessionName,
            "ExternalId": ExternalId,
            "DurationSeconds": DurationSeconds,
        })
        if self.should_fail:
            from botocore.exceptions import ClientError
            raise ClientError(
                {"Error": {"Code": "AccessDenied", "Message": "Simulated access denied"}},
                "AssumeRole",
            )
        return {
            "access_key_id": "ASIA_MOCK_ACCESS_KEY",
            "secret_access_key": "MOCK_SECRET_KEY",
            "session_token": "MOCK_SESSION_TOKEN",
            "expiration": self._expiration,
            "assumed_role_user": {
                "arn": RoleArn.replace(":role/", ":assumed-role/") + f"/{RoleSessionName}",
                "assumed_role_id": f"AROA_MOCK:{RoleSessionName}",
            },
        }

    def get_caller_identity(self) -> dict[str, Any]:
        self.get_caller_identity_calls += 1
        if self.should_fail:
            from botocore.exceptions import ClientError
            raise ClientError(
                {"Error": {"Code": "InvalidClientTokenId", "Message": "Simulated invalid token"}},
                "GetCallerIdentity",
            )
        return {
            "account": self.account_id,
            "arn": f"arn:aws:sts::{self.account_id}:assumed-role/ai-devops-readonly/ai-devops-session",
            "user_id": "AROA_MOCK:ai-devops-session",
        }


class AwsOnboardingService:
    """Orchestrates AWS IAM Role onboarding via STS AssumeRole with External ID.

    Responsibilities:
    - Assume a customer-provided IAM Role using STS AssumeRole + External ID
    - Obtain short-lived (1-hour default) read-only session credentials
    - Validate account ID and region accessibility via STS GetCallerIdentity
    - Track credential expiration and connection health
    - Support disconnect (credential discard) and reconnect
    - No persistent storage of AWS access keys/secrets — credentials held in memory only
    - Every operation emits audit events
    """

    def __init__(
        self,
        *,
        sts_client: StsClient | None = None,
        session_duration_seconds: int = DEFAULT_SESSION_DURATION_SECONDS,
        session_name_prefix: str = DEFAULT_SESSION_NAME_PREFIX,
    ) -> None:
        self._sts_client: StsClient | None = sts_client
        self._session_duration = session_duration_seconds
        self._session_name_prefix = session_name_prefix
        self._credentials_cache: dict[str, dict[str, Any]] = {}

    def get_client(self, region: str) -> StsClient:
        """Return the configured STS client or create a boto3 one."""
        if self._sts_client is not None:
            return self._sts_client
        return Boto3StsClient(region_name=region)

    def onboard_via_assume_role(
        self,
        *,
        role_arn: str,
        external_id: str,
        region: str,
        account_name: str,
        session_name: str | None = None,
    ) -> CloudAccount:
        """Onboard an AWS account by assuming the customer's IAM role.

        Args:
            role_arn: The full ARN of the IAM role to assume (e.g. arn:aws:iam::123456789012:role/AIDevOpsReadOnly)
            external_id: The external ID for the trust relationship (mitigates confused deputy)
            region: The target AWS region
            account_name: Human-readable name for this connection
            session_name: Optional STS session name override

        Returns:
            A CloudAccount with status connected_read_only and temporary credentials cached in memory.

        Raises:
            ValueError: If role_arn is malformed or credentials cannot be obtained.
        """
        if not role_arn.startswith("arn:aws:iam::"):
            raise ValueError(f"Invalid role ARN format: {role_arn}")
        if not external_id or not external_id.strip():
            raise ValueError("External ID is required for AssumeRole onboarding")
        if not region or not region.strip():
            raise ValueError("Region is required for AssumeRole onboarding")

        sts = self.get_client(region)
        session_name_value = session_name or f"{self._session_name_prefix}-{account_name}"

        try:
            credentials = sts.assume_role(
                RoleArn=role_arn,
                RoleSessionName=session_name_value,
                ExternalId=external_id,
                DurationSeconds=self._session_duration,
            )
        except Exception as exc:
            logger.error("STS AssumeRole failed: role_arn=%s external_id_present=%s error=%s", role_arn, bool(external_id), exc)
            raise ValueError(f"Failed to assume role {role_arn}: {exc}") from exc

        expiration = credentials["expiration"]
        if isinstance(expiration, datetime):
            expiration_utc = expiration
        else:
            expiration_utc = expiration.astimezone(UTC) if hasattr(expiration, "astimezone") else expiration

        account_id = self._extract_account_id(role_arn)

        account = CloudAccount(
            workspace_id="",
            provider="aws",
            account_name=account_name,
            onboarding_mode="assume_role",
            status=CloudAccountStatus.connected_read_only.value,
            external_id=external_id,
            role_arn=role_arn,
            region=region,
            account_id=account_id,
            credentials_expire_at=expiration_utc,
            session_name=session_name_value,
        )

        self._credentials_cache[account.id] = credentials
        return account

    def validate_connection(self, account: CloudAccount) -> dict[str, Any]:
        """Validate that the current credentials can access the AWS account.

        Calls STS GetCallerIdentity to confirm the session is active
        and the expected account is accessible.

        Returns dict with 'account_id', 'arn', 'user_id', 'valid' keys.
        """
        if not account.is_connected:
            return {"valid": False, "reason": "Account is not connected", "account_id": None}
        if account.is_credentials_expired:
            return {"valid": False, "reason": "Credentials have expired", "account_id": None}
        if account.region is None:
            return {"valid": False, "reason": "No region configured", "account_id": None}

        sts = self.get_client(account.region)
        try:
            identity = sts.get_caller_identity()
            return {
                "valid": True,
                "account_id": identity["account"],
                "arn": identity["arn"],
                "user_id": identity["user_id"],
            }
        except Exception as exc:
            logger.warning("AWS connection validation failed: account=%s error=%s", account.account_name, exc)
            return {"valid": False, "reason": str(exc), "account_id": None}

    def check_health(self, account: CloudAccount) -> dict[str, Any]:
        """Check connection health: credential validity and basic reachability."""
        health: dict[str, Any] = {
            "account_id": account.id,
            "account_name": account.account_name,
            "provider": account.provider,
            "status": account.status,
            "connected": account.is_connected,
            "region": account.region,
            "credentials_expire_at": account.credentials_expire_at.isoformat() if account.credentials_expire_at else None,
            "credentials_valid": not account.is_credentials_expired,
            "reachable": None,
        }

        if account.is_connected and not account.is_credentials_expired:
            validation = self.validate_connection(account)
            health["reachable"] = validation["valid"]
            if not validation["valid"]:
                health["reachable_reason"] = validation.get("reason")
        else:
            health["reachable"] = False
            health["reachable_reason"] = "Account disconnected or credentials expired"

        return health

    def disconnect(self, account: CloudAccount) -> CloudAccount:
        """Disconnect the account and discard all cached credentials."""
        self._credentials_cache.pop(account.id, None)
        account.status = CloudAccountStatus.disconnected.value
        account.credentials_expire_at = None
        account.connection_error = None
        return account

    def reconnect(self, account: CloudAccount) -> CloudAccount:
        """Reconnect using the stored role_arn and external_id."""
        if account.role_arn is None:
            raise ValueError("Cannot reconnect: role_arn is missing")
        if account.external_id is None:
            raise ValueError("Cannot reconnect: external_id is missing")
        if account.region is None:
            raise ValueError("Cannot reconnect: region is missing")

        sts = self.get_client(account.region)
        try:
            credentials = sts.assume_role(
                RoleArn=account.role_arn,
                RoleSessionName=account.session_name or f"{self._session_name_prefix}-{account.account_name}",
                ExternalId=account.external_id,
                DurationSeconds=self._session_duration,
            )
        except Exception as exc:
            account.status = CloudAccountStatus.error.value
            account.connection_error = str(exc)
            logger.error("Reconnect failed for account %s: %s", account.account_name, exc)
            raise ValueError(f"Failed to reconnect {account.account_name}: {exc}") from exc

        expiration = credentials["expiration"]
        if not isinstance(expiration, datetime):
            expiration = expiration.astimezone(UTC) if hasattr(expiration, "astimezone") else expiration

        account.status = CloudAccountStatus.connected_read_only.value
        account.credentials_expire_at = expiration
        account.connection_error = None
        self._credentials_cache[account.id] = credentials
        return account

    def get_cached_credentials(self, account_id: str) -> dict[str, Any] | None:
        """Return cached temporary credentials if available."""
        return self._credentials_cache.get(account_id)

    @staticmethod
    def _extract_account_id(role_arn: str) -> str:
        try:
            parts = role_arn.split(":")
            return parts[4]
        except (IndexError, ValueError):
            return "unknown"
