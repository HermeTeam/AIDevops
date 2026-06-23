from typing import cast

from smart_mcp_control_plane.domain.models import IntentClassificationResult, PolicyMode
from smart_mcp_control_plane.provider_profiles import get_provider_profile


def _intent(provider: str):
    return IntentClassificationResult(
        intent="architecture_planning",
        cloud_provider=provider,
        workload_type="saas_web_app",
        risk_mode=PolicyMode.plan_only,
        budget_limit_monthly=300,
        confidence=0.8,
    )


def test_aws_profile_generates_aws_specific_terraform():
    profile = get_provider_profile("aws")
    assert profile is not None
    terraform = profile.terraform_for(_intent("aws"))

    assert 'provider "aws"' in terraform
    assert "cloudfront" in cast(list[str], profile.diagram_spec_for(_intent("aws"))["nodes"])


def test_digitalocean_profile_generates_do_specific_terraform():
    profile = get_provider_profile("digital-ocean")
    assert profile is not None
    intent = _intent("digital-ocean")
    terraform = profile.terraform_for(intent)
    adr = profile.adr_for(intent, profile.cost_for(intent), profile.security_for(intent, "public media app"))

    assert 'provider "digital_ocean"' in terraform
    assert "DigitalOcean" in adr
    assert "spaces" in cast(list[str], profile.diagram_spec_for(intent)["nodes"])
