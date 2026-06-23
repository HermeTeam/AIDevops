from __future__ import annotations

import hashlib

from smart_mcp_control_plane.domain.models import ProviderCatalogSummary
from smart_mcp_control_plane.provider_profiles import has_provider_profile
from smart_mcp_control_plane.services.catalog_loader import get_catalog_root, load_catalog


class ProviderCatalogService:
    def __init__(self, *, enabled_provider_ids: list[str]) -> None:
        self.enabled_provider_ids = enabled_provider_ids

    def available_provider_ids(self) -> list[str]:
        catalog_root = get_catalog_root()
        provider_ids = [
            provider_id
            for provider_id in self.enabled_provider_ids
            if (catalog_root / provider_id / "servers.json").exists()
        ]
        return sorted(dict.fromkeys(provider_ids))

    def summaries(self) -> list[ProviderCatalogSummary]:
        summaries: list[ProviderCatalogSummary] = []
        catalog_root = get_catalog_root()
        for provider_id in self.available_provider_ids():
            servers = load_catalog(provider=provider_id)
            categories = sorted({server.catalog_id for server in servers})
            summaries.append(
                ProviderCatalogSummary(
                    provider_id=provider_id,
                    display_name=_display_name(provider_id),
                    catalog_present=(catalog_root / provider_id / "servers.json").exists(),
                    server_count=len(servers),
                    available_categories=categories,
                    supports_internal_planning_profile=has_provider_profile(provider_id),
                    connection_ready=True,
                    missing_requirements=[],
                )
            )
        return summaries

    def summary_map(self) -> dict[str, ProviderCatalogSummary]:
        return {summary.provider_id: summary for summary in self.summaries()}

    def default_provider_id(self) -> str:
        available = self.available_provider_ids()
        if not available:
            return "aws"
        return available[0]

    def catalog_hash(self) -> str:
        catalog_root = get_catalog_root()
        digest = hashlib.sha256()
        for provider_id in self.available_provider_ids():
            path = catalog_root / provider_id / "servers.json"
            if path.exists():
                digest.update(str(path).encode())
                digest.update(path.read_bytes())
        return digest.hexdigest()


def _display_name(provider_id: str) -> str:
    return provider_id.replace("-", " ").title()
