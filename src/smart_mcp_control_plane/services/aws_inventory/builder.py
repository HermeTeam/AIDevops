"""
AWS Resource Inventory Builder.

Orchestrates resource discovery from multiple sources (boto3, static data,
terraform state) into a unified ResourceInventory with evidence tracking.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, UTC
from typing import Any

from smart_mcp_control_plane.services.aws_inventory.models import (
    AwsResource,
    EvidenceRecord,
    ResourceDependency,
    ResourceInventory,
    ResourceSnapshot,
)
from smart_mcp_control_plane.services.aws_inventory.graphs import DependencyGraph


def _utc_now() -> datetime:
    return datetime.now(UTC)


class InventoryBuilder:
    """Builds a ResourceInventory from discovered AWS resources.

    Supports two modes:
    - Static ingestion: feed pre-collected resource dicts (for testing or offline use)
    - Live discovery: uses boto3 collectors when AWS credentials are available

    Every resource ingested carries an EvidenceRecord with source and timestamp.
    """

    def __init__(self, account_id: str, region: str) -> None:
        self._account_id = account_id
        self._region = region
        self._resources: list[AwsResource] = []
        self._dependency_graph = DependencyGraph()

    def ingest_static(
        self,
        collector_name: str,
        data: list[dict[str, Any]],
        *,
        source: str | None = None,
    ) -> None:
        """Ingest pre-collected resource data from a named collector.

        Each dict in data must have at minimum: resource_id, resource_type.
        Optional: name, properties, tags, public_access.

        Args:
            collector_name: Logical name of the data source (e.g. 'ec2', 's3')
            data: List of resource dicts
            source: Override evidence source; defaults to 'static.collector_name'
        """
        evidence = EvidenceRecord(
            source=source or f"static.{collector_name}",
            timestamp=_utc_now(),
        )
        for item in data:
            resource = AwsResource(
                resource_id=item["resource_id"],
                resource_type=item["resource_type"],
                name=item.get("name", ""),
                account_id=item.get("account_id", self._account_id),
                region=item.get("region", self._region),
                properties=item.get("properties", {}),
                tags=item.get("tags", {}),
                public_access=item.get("public_access", False),
                evidence=[evidence],
            )
            self._resources.append(resource)

    def apply_dependency_graph(self, graph: DependencyGraph) -> None:
        """Merge dependency edges from an external graph into this builder."""
        for dep in graph.edges():
            self._dependency_graph.add_edge(
                parent_id=dep.parent_id,
                child_id=dep.child_id,
                dependency_type=dep.dependency_type,
                evidence=dep.evidence,
            )

    def build(self) -> ResourceInventory:
        """Build the complete ResourceInventory from all ingested data."""
        inv = ResourceInventory(
            account_id=self._account_id,
            region=self._region,
            snapshot_timestamp=_utc_now(),
        )
        for resource in self._resources:
            inv.add_resource(resource, update_last_seen=True)
        for dep in self._dependency_graph.edges():
            inv.add_dependency(dep)
        return inv

    def build_snapshot(self) -> ResourceSnapshot:
        """Build the inventory and capture it as a snapshot."""
        inventory = self.build()
        return ResourceSnapshot.capture(inventory)


def compute_response_hash(response_data: dict[str, Any] | str) -> str:
    """Compute a SHA-256 hash of a raw upstream API response for evidence integrity."""
    if isinstance(response_data, dict):
        payload = json.dumps(response_data, sort_keys=True, default=str).encode("utf-8")
    else:
        payload = response_data.encode("utf-8")
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"
