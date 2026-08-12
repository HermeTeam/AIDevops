"""
AWS Resource Inventory - Core domain models.

Provides unified resource model, evidence tracking, dependency graph,
snapshot capture, and diff computation.
"""

from __future__ import annotations

from datetime import datetime, UTC
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def _utc_now() -> datetime:
    return datetime.now(UTC)


class PublicAccessCategory(str, Enum):
    PUBLIC = "public"
    PRIVATE = "private"
    UNKNOWN = "unknown"


class ResourceDependencyType(str, Enum):
    NETWORK = "network"
    SECURITY = "security"
    DATA = "data"
    DNS = "dns"
    IAM = "iam"
    COMPUTE = "compute"
    STORAGE = "storage"


class EvidenceRecord(BaseModel):
    """Every fact about a resource carries a source and a timestamp.

    This is the fundamental building block of trust: nothing enters the
    inventory without a recorded provenance chain.
    """

    source: str = Field(..., description="Canonical source identifier, e.g. 'aws.ec2.describe_instances' or 'terraform.state'")
    timestamp: datetime = Field(default_factory=_utc_now, description="When the evidence was collected")
    method: str = Field(default="", description="Specific API method or tool used")
    raw_response_hash: str = Field(default="", description="SHA-256 hash of the raw upstream response for integrity verification")

    def __hash__(self) -> int:
        return hash((self.source, self.timestamp, self.raw_response_hash))


class AwsResource(BaseModel):
    """Unified model for any AWS resource discovered in the account."""

    resource_id: str = Field(..., description="Unique identifier, preferably ARN")
    resource_type: str = Field(..., description="CloudFormation resource type, e.g. 'AWS::EC2::Instance'")
    name: str = Field(default="", description="Human-readable name or tag-derived label")
    account_id: str = Field(..., description="12-digit AWS account ID")
    region: str = Field(..., description="AWS region, e.g. 'us-east-1'")
    properties: dict[str, Any] = Field(default_factory=dict, description="Resource-specific properties (state, configuration, etc.)")
    tags: dict[str, str] = Field(default_factory=dict, description="AWS resource tags")
    public_access: bool = Field(default=False, description="Whether the resource is reachable from the public internet")
    evidence: list[EvidenceRecord] = Field(default_factory=list, description="Provenance chain: sources and timestamps for every fact")
    discovered_at: datetime = Field(default_factory=_utc_now, description="When this resource was first discovered")
    last_seen_at: datetime = Field(default_factory=_utc_now, description="When this resource was last confirmed to exist")

    def classify_public_access(self) -> PublicAccessCategory:
        """Classify the public exposure of this resource."""
        if self.public_access:
            return PublicAccessCategory.PUBLIC
        return PublicAccessCategory.PRIVATE

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, AwsResource):
            return NotImplemented
        return self.resource_id == other.resource_id

    def __hash__(self) -> int:
        return hash(self.resource_id)


class ResourceDependency(BaseModel):
    """Directed edge in the resource dependency graph.

    parent_id depends on child_id.
    Example: EC2 instance (parent) depends on a Security Group (child).
    """

    parent_id: str = Field(..., description="Resource ID of the dependent")
    child_id: str = Field(..., description="Resource ID of the dependency")
    dependency_type: ResourceDependencyType = Field(..., description="Category of the relationship")
    evidence: EvidenceRecord = Field(..., description="How this dependency was discovered")

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ResourceDependency):
            return NotImplemented
        return (
            self.parent_id == other.parent_id
            and self.child_id == other.child_id
            and self.dependency_type == other.dependency_type
        )

    def __hash__(self) -> int:
        return hash((self.parent_id, self.child_id, self.dependency_type))


class ResourceInventory(BaseModel):
    """Complete inventory of AWS resources for an account/region.

    Aggregates all discovered resources, their dependencies, and provides
    query methods for analysis.
    """

    account_id: str = Field(..., description="AWS account ID")
    region: str = Field(..., description="AWS region")
    resources: dict[str, AwsResource] = Field(default_factory=dict, description="All resources keyed by resource_id")
    dependencies: list[ResourceDependency] = Field(default_factory=list, description="All dependency relationships")
    snapshot_timestamp: datetime = Field(default_factory=_utc_now, description="When this inventory was assembled")

    def add_resource(self, resource: AwsResource, *, update_last_seen: bool = True) -> None:
        """Add or update a resource in the inventory."""
        if update_last_seen:
            resource.last_seen_at = _utc_now()
        self.resources[resource.resource_id] = resource

    def add_dependency(self, dependency: ResourceDependency) -> None:
        """Add a dependency to the inventory."""
        if dependency not in self.dependencies:
            self.dependencies.append(dependency)

    def get_resources_by_type(self, resource_type: str) -> list[AwsResource]:
        """Return all resources of a specific CloudFormation type."""
        return [r for r in self.resources.values() if r.resource_type == resource_type]

    def public_resources(self) -> list[AwsResource]:
        """Return resources with public access."""
        return [r for r in self.resources.values() if r.classify_public_access() == PublicAccessCategory.PUBLIC]

    def private_resources(self) -> list[AwsResource]:
        """Return resources without public access."""
        return [r for r in self.resources.values() if r.classify_public_access() == PublicAccessCategory.PRIVATE]

    def dependencies_for_resource(self, resource_id: str) -> list[ResourceDependency]:
        """Return all dependencies where the given resource is the parent (depends on others)."""
        return [d for d in self.dependencies if d.parent_id == resource_id]

    def dependents_of_resource(self, resource_id: str) -> list[ResourceDependency]:
        """Return all dependencies where the given resource is the child (others depend on it)."""
        return [d for d in self.dependencies if d.child_id == resource_id]

    def resource_count_by_type(self) -> dict[str, int]:
        """Return a mapping of resource type to count."""
        counts: dict[str, int] = {}
        for r in self.resources.values():
            counts[r.resource_type] = counts.get(r.resource_type, 0) + 1
        return counts

    def summary(self) -> dict[str, Any]:
        """Return a human-readable summary of the inventory."""
        public_count = len(self.public_resources())
        private_count = len(self.private_resources())
        return {
            "account_id": self.account_id,
            "region": self.region,
            "snapshot_timestamp": self.snapshot_timestamp.isoformat(),
            "total_resources": len(self.resources),
            "total_dependencies": len(self.dependencies),
            "public_resources": public_count,
            "private_resources": private_count,
            "resource_types": self.resource_count_by_type(),
        }


class ResourceSnapshot(BaseModel):
    """Point-in-time capture of a ResourceInventory.

    Snapshots enable diff-based drift detection: capture before, capture
    after, then compute the difference.
    """

    snapshot_id: str = Field(default_factory=lambda: str(uuid4()), description="Unique snapshot identifier")
    account_id: str
    region: str
    created_at: datetime = Field(default_factory=_utc_now, description="When this snapshot was taken")
    resources: dict[str, AwsResource] = Field(default_factory=dict, description="Resource state at capture time")
    dependencies: list[ResourceDependency] = Field(default_factory=list, description="Dependency state at capture time")

    @classmethod
    def capture(cls, inventory: ResourceInventory) -> ResourceSnapshot:
        """Create a snapshot from an inventory."""
        return cls(
            account_id=inventory.account_id,
            region=inventory.region,
            resources=dict(inventory.resources),
            dependencies=list(inventory.dependencies),
            created_at=_utc_now(),
        )


class SnapshotDiff(BaseModel):
    """Result of comparing two snapshots.

    Detects added, removed, and modified resources, plus dependency changes.
    """

    added: dict[str, AwsResource] = Field(default_factory=dict, description="Resources present only in the newer snapshot")
    removed: dict[str, AwsResource] = Field(default_factory=dict, description="Resources present only in the older snapshot")
    modified: dict[str, AwsResource] = Field(default_factory=dict, description="Resources that changed between snapshots")
    added_dependencies: list[ResourceDependency] = Field(default_factory=list, description="New dependencies")
    removed_dependencies: list[ResourceDependency] = Field(default_factory=list, description="Removed dependencies")

    @classmethod
    def compute(cls, old: ResourceSnapshot, new: ResourceSnapshot) -> SnapshotDiff:
        """Compute the diff between two snapshots.

        Comparisons exclude transient timestamp fields (discovered_at, last_seen_at) 
        to avoid false-positive modifications when two identical resources were 
        instantiated at different times.
        """
        _EXCLUDE_FIELDS = {"discovered_at", "last_seen_at"}

        def _content_dump(r: AwsResource) -> dict[str, Any]:
            d = r.model_dump()
            for field in _EXCLUDE_FIELDS:
                d.pop(field, None)
            return d

        added: dict[str, AwsResource] = {}
        removed: dict[str, AwsResource] = {}
        modified: dict[str, AwsResource] = {}

        for rid, resource in new.resources.items():
            if rid not in old.resources:
                added[rid] = resource
            elif _content_dump(resource) != _content_dump(old.resources[rid]):
                modified[rid] = resource

        for rid, resource in old.resources.items():
            if rid not in new.resources:
                removed[rid] = resource

        old_dep_set = {(d.parent_id, d.child_id, d.dependency_type) for d in old.dependencies}
        new_dep_set = {(d.parent_id, d.child_id, d.dependency_type) for d in new.dependencies}

        added_deps = [d for d in new.dependencies if (d.parent_id, d.child_id, d.dependency_type) not in old_dep_set]
        removed_deps = [d for d in old.dependencies if (d.parent_id, d.child_id, d.dependency_type) not in new_dep_set]

        return cls(
            added=added,
            removed=removed,
            modified=modified,
            added_dependencies=added_deps,
            removed_dependencies=removed_deps,
        )

    def has_changes(self) -> bool:
        """Return True if any changes were detected."""
        return bool(self.added or self.removed or self.modified or self.added_dependencies or self.removed_dependencies)

    def summary(self) -> dict[str, Any]:
        """Return a human-readable diff summary."""
        return {
            "added_count": len(self.added),
            "removed_count": len(self.removed),
            "modified_count": len(self.modified),
            "added_dependencies": len(self.added_dependencies),
            "removed_dependencies": len(self.removed_dependencies),
            "has_changes": self.has_changes(),
        }