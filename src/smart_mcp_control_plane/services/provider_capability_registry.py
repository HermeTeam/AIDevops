from __future__ import annotations

from smart_mcp_control_plane.domain.models import ProviderCatalogSummary


class ProviderCapabilityRegistry:
    def __init__(self, summaries: list[ProviderCatalogSummary]) -> None:
        self._summaries = {summary.provider_id: summary for summary in summaries}

    def get(self, provider_id: str) -> ProviderCatalogSummary | None:
        return self._summaries.get(provider_id)

    def supports_internal_planning(self, provider_id: str) -> bool:
        summary = self.get(provider_id)
        return bool(summary and summary.supports_internal_planning_profile)

    def available_provider_ids(self) -> list[str]:
        return sorted(self._summaries)

    def summary_map(self) -> dict[str, ProviderCatalogSummary]:
        return dict(self._summaries)
