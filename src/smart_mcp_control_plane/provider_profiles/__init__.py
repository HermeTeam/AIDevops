from __future__ import annotations

from smart_mcp_control_plane.provider_profiles.base import ProviderPlanningProfile


PROVIDER_PROFILES: dict[str, ProviderPlanningProfile] = {
    "aws": ProviderPlanningProfile(
        provider_id="aws",
        display_name="AWS",
        default_region="us-east-1",
        compute_service="ecs",
        database_service="rds",
        cache_service="redis",
        object_storage_service="s3",
        edge_service="cloudfront",
    ),
    "digital-ocean": ProviderPlanningProfile(
        provider_id="digital-ocean",
        display_name="DigitalOcean",
        default_region="nyc1",
        compute_service="app-platform",
        database_service="managed-postgres",
        cache_service="managed-valkey",
        object_storage_service="spaces",
        edge_service="load-balancer",
    ),
    "azure": ProviderPlanningProfile(
        provider_id="azure",
        display_name="Azure",
        default_region="eastus",
        compute_service="container-apps",
        database_service="azure-postgresql",
        cache_service="azure-cache-redis",
        object_storage_service="blob-storage",
        edge_service="front-door",
    ),
    "google-cloud": ProviderPlanningProfile(
        provider_id="google-cloud",
        display_name="Google Cloud",
        default_region="us-central1",
        compute_service="cloud-run",
        database_service="cloud-sql",
        cache_service="memorystore",
        object_storage_service="cloud-storage",
        edge_service="cloud-cdn",
    ),
    "hetzner": ProviderPlanningProfile(
        provider_id="hetzner",
        display_name="Hetzner",
        default_region="fsn1",
        compute_service="cloud-server",
        database_service="managed-postgres",
        cache_service="managed-redis",
        object_storage_service="object-storage",
        edge_service="load-balancer",
    ),
    "alibaba-cloud": ProviderPlanningProfile(
        provider_id="alibaba-cloud",
        display_name="Alibaba Cloud",
        default_region="cn-hangzhou",
        compute_service="ecs",
        database_service="rds",
        cache_service="redis",
        object_storage_service="oss",
        edge_service="cdn",
    ),
}


def get_provider_profile(provider_id: str) -> ProviderPlanningProfile | None:
    return PROVIDER_PROFILES.get(provider_id)


def has_provider_profile(provider_id: str) -> bool:
    return provider_id in PROVIDER_PROFILES
