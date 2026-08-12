"""
Tests for AWS Resource Inventory and Evidence Graph.

Following TDD: every test must fail first (RED), then pass with minimal code (GREEN).
"""

from __future__ import annotations

from datetime import datetime, timedelta, UTC

import pytest

from smart_mcp_control_plane.services.aws_inventory.models import (
    AwsResource,
    EvidenceRecord,
    ResourceDependency,
    ResourceDependencyType,
    ResourceInventory,
    ResourceSnapshot,
    SnapshotDiff,
    PublicAccessCategory,
)


class TestEvidenceRecord:
    """Every fact about a resource must carry provenance."""

    def test_evidence_requires_source_and_timestamp(self):
        ev = EvidenceRecord(
            source="aws.ec2.describe_instances",
            timestamp=datetime(2026, 8, 12, 10, 0, 0, tzinfo=UTC),
        )
        assert ev.source == "aws.ec2.describe_instances"
        assert ev.timestamp.isoformat() == "2026-08-12T10:00:00+00:00"

    def test_evidence_defaults_timestamp_to_now(self):
        before = datetime.now(UTC)
        ev = EvidenceRecord(source="aws.s3.list_buckets")
        after = datetime.now(UTC)
        assert before <= ev.timestamp <= after

    def test_evidence_captures_raw_response_hash(self):
        ev = EvidenceRecord(
            source="aws.rds.describe_db_instances",
            raw_response_hash="sha256:abc123",
        )
        assert ev.raw_response_hash == "sha256:abc123"

    def test_evidence_captures_api_method(self):
        ev = EvidenceRecord(
            source="aws.ec2.describe_vpcs",
            method="describe_vpcs",
        )
        assert ev.method == "describe_vpcs"

    def test_evidence_repr_is_readable(self):
        ev = EvidenceRecord(
            source="aws.lambda.list_functions",
            timestamp=datetime(2026, 8, 12, tzinfo=UTC),
        )
        r = repr(ev)
        assert "aws.lambda.list_functions" in r
        assert "2026" in r


class TestAwsResource:
    """Unified model for any AWS resource type."""

    def test_minimal_resource_creation(self):
        r = AwsResource(
            resource_id="arn:aws:ec2:us-east-1:123456789012:instance/i-abc123",
            resource_type="AWS::EC2::Instance",
            account_id="123456789012",
            region="us-east-1",
        )
        assert r.resource_id == "arn:aws:ec2:us-east-1:123456789012:instance/i-abc123"
        assert r.resource_type == "AWS::EC2::Instance"
        assert r.account_id == "123456789012"
        assert r.region == "us-east-1"
        assert r.name == ""
        assert r.properties == {}
        assert r.tags == {}
        assert r.evidence == []
        assert r.discovered_at is not None
        assert r.last_seen_at is not None

    def test_resource_with_all_fields(self):
        evidence = EvidenceRecord(
            source="aws.ec2.describe_instances",
            timestamp=datetime(2026, 8, 12, tzinfo=UTC),
        )
        r = AwsResource(
            resource_id="arn:aws:rds:eu-west-1:123456789012:db:mydb",
            resource_type="AWS::RDS::DBInstance",
            name="my-production-db",
            account_id="123456789012",
            region="eu-west-1",
            properties={"engine": "postgres", "engine_version": "16.3", "storage": 100},
            tags={"Environment": "production", "Team": "platform"},
            public_access=False,
            evidence=[evidence],
        )
        assert r.name == "my-production-db"
        assert r.properties["engine"] == "postgres"
        assert r.tags["Environment"] == "production"
        assert r.public_access is False
        assert len(r.evidence) == 1
        assert r.evidence[0].source == "aws.ec2.describe_instances"

    def test_resource_public_access_field(self):
        private = AwsResource(
            resource_id="arn:aws:ec2:us-east-1:123456789012:subnet/subnet-private",
            resource_type="AWS::EC2::Subnet",
            account_id="123456789012",
            region="us-east-1",
            public_access=False,
        )
        public = AwsResource(
            resource_id="arn:aws:cloudfront:us-east-1:123456789012:distribution/E123ABC",
            resource_type="AWS::CloudFront::Distribution",
            account_id="123456789012",
            region="us-east-1",
            public_access=True,
        )
        assert private.public_access is False
        assert public.public_access is True

    def test_resource_classify_public_access(self):
        ec2_public = AwsResource(
            resource_id="i-12345",
            resource_type="AWS::EC2::Instance",
            account_id="123456789012",
            region="us-east-1",
            public_access=True,
        )
        s3_private = AwsResource(
            resource_id="my-bucket",
            resource_type="AWS::S3::Bucket",
            account_id="123456789012",
            region="us-east-1",
            public_access=False,
        )
        assert ec2_public.classify_public_access() == PublicAccessCategory.PUBLIC
        assert s3_private.classify_public_access() == PublicAccessCategory.PRIVATE

    def test_resource_without_public_access_defaults_private(self):
        r = AwsResource(
            resource_id="arn:aws:lambda:us-east-1:123456789012:function:my-func",
            resource_type="AWS::Lambda::Function",
            account_id="123456789012",
            region="us-east-1",
        )
        assert r.classify_public_access() == PublicAccessCategory.PRIVATE

    def test_resource_equality_by_resource_id(self):
        a = AwsResource(resource_id="arn:...:i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x")
        b = AwsResource(resource_id="arn:...:i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x")
        c = AwsResource(resource_id="arn:...:i-2", resource_type="AWS::EC2::Instance", account_id="1", region="x")
        assert a == b
        assert a != c

    def test_resource_hashable(self):
        r = AwsResource(resource_id="arn:...:i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x")
        s = {r}
        assert len(s) == 1


class TestResourceDependency:
    """Links resources together in a dependency graph."""

    def test_network_dependency(self):
        dep = ResourceDependency(
            parent_id="arn:...:instance/i-abc",
            child_id="arn:...:security-group/sg-xyz",
            dependency_type=ResourceDependencyType.NETWORK,
            evidence=EvidenceRecord(
                source="aws.ec2.describe_instances",
                timestamp=datetime(2026, 8, 12, tzinfo=UTC),
            ),
        )
        assert dep.parent_id == "arn:...:instance/i-abc"
        assert dep.child_id == "arn:...:security-group/sg-xyz"
        assert dep.dependency_type == ResourceDependencyType.NETWORK
        assert dep.evidence is not None

    def test_dependency_types(self):
        assert {t.value for t in ResourceDependencyType} == {
            "network", "security", "data", "dns", "iam", "compute", "storage",
        }

    def test_dependency_equality(self):
        ev = EvidenceRecord(source="aws.ec2.describe_instances")
        a = ResourceDependency(parent_id="p", child_id="c", dependency_type="network", evidence=ev)
        b = ResourceDependency(parent_id="p", child_id="c", dependency_type="network", evidence=ev)
        assert a == b


class TestResourceInventory:
    """The inventory aggregates resources and dependencies."""

    def test_empty_inventory(self):
        inv = ResourceInventory(
            account_id="123456789012",
            region="us-east-1",
        )
        assert inv.account_id == "123456789012"
        assert inv.region == "us-east-1"
        assert len(inv.resources) == 0
        assert len(inv.dependencies) == 0

    def test_add_resource(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        r = AwsResource(
            resource_id="arn:...:instance/i-1",
            resource_type="AWS::EC2::Instance",
            account_id="123456789012",
            region="us-east-1",
        )
        inv.add_resource(r)
        assert len(inv.resources) == 1
        assert inv.resources["arn:...:instance/i-1"] is r

    def test_add_resource_updates_last_seen(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        original_time = datetime(2026, 1, 1, tzinfo=UTC)
        r = AwsResource(
            resource_id="arn:...:instance/i-1",
            resource_type="AWS::EC2::Instance",
            account_id="123456789012",
            region="us-east-1",
            discovered_at=original_time,
            last_seen_at=original_time,
        )
        inv.add_resource(r)
        assert inv.resources["arn:...:instance/i-1"].last_seen_at >= original_time

    def test_add_dependency(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        dep = ResourceDependency(
            parent_id="p1",
            child_id="c1",
            dependency_type="network",
            evidence=EvidenceRecord(source="test"),
        )
        inv.add_dependency(dep)
        assert len(inv.dependencies) == 1

    def test_get_resources_by_type(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        inv.add_resource(AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x"))
        inv.add_resource(AwsResource(resource_id="s3-1", resource_type="AWS::S3::Bucket", account_id="1", region="x"))
        inv.add_resource(AwsResource(resource_id="i-2", resource_type="AWS::EC2::Instance", account_id="1", region="x"))

        ec2 = inv.get_resources_by_type("AWS::EC2::Instance")
        assert len(ec2) == 2
        assert {r.resource_id for r in ec2} == {"i-1", "i-2"}

    def test_get_resources_by_type_unknown_returns_empty(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        assert inv.get_resources_by_type("AWS::NoSuch::Type") == []

    def test_public_resources(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        inv.add_resource(AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x", public_access=False))
        inv.add_resource(AwsResource(resource_id="cf-1", resource_type="AWS::CloudFront::Distribution", account_id="1", region="x", public_access=True))
        inv.add_resource(AwsResource(resource_id="alb-1", resource_type="AWS::ElasticLoadBalancingV2::LoadBalancer", account_id="1", region="x", public_access=True))

        public = inv.public_resources()
        assert len(public) == 2
        assert {r.resource_id for r in public} == {"cf-1", "alb-1"}

    def test_private_resources(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        inv.add_resource(AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x", public_access=False))
        inv.add_resource(AwsResource(resource_id="cf-1", resource_type="AWS::CloudFront::Distribution", account_id="1", region="x", public_access=True))

        private = inv.private_resources()
        assert len(private) == 1
        assert private[0].resource_id == "i-1"

    def test_dependencies_for_resource(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        inv.add_resource(AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x"))
        inv.add_dependency(ResourceDependency(parent_id="i-1", child_id="sg-1", dependency_type="security", evidence=EvidenceRecord(source="test")))
        inv.add_dependency(ResourceDependency(parent_id="i-1", child_id="subnet-1", dependency_type="network", evidence=EvidenceRecord(source="test")))
        inv.add_dependency(ResourceDependency(parent_id="other", child_id="sg-1", dependency_type="security", evidence=EvidenceRecord(source="test")))

        deps = inv.dependencies_for_resource("i-1")
        assert len(deps) == 2

    def test_dependencies_for_resource_unknown_returns_empty(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        assert inv.dependencies_for_resource("unknown") == []

    def test_resource_count_by_type(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        inv.add_resource(AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x"))
        inv.add_resource(AwsResource(resource_id="i-2", resource_type="AWS::EC2::Instance", account_id="1", region="x"))
        inv.add_resource(AwsResource(resource_id="sg-1", resource_type="AWS::EC2::SecurityGroup", account_id="1", region="x"))

        counts = inv.resource_count_by_type()
        assert counts["AWS::EC2::Instance"] == 2
        assert counts["AWS::EC2::SecurityGroup"] == 1

    def test_summary_returns_key_metrics(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        inv.add_resource(AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x", public_access=False))
        inv.add_resource(AwsResource(resource_id="cf-1", resource_type="AWS::CloudFront::Distribution", account_id="1", region="x", public_access=True))
        inv.add_dependency(ResourceDependency(parent_id="i-1", child_id="sg-1", dependency_type="security", evidence=EvidenceRecord(source="test")))

        summary = inv.summary()
        assert summary["account_id"] == "123456789012"
        assert summary["region"] == "us-east-1"
        assert summary["total_resources"] == 2
        assert summary["total_dependencies"] == 1
        assert summary["public_resources"] == 1
        assert summary["private_resources"] == 1


class TestResourceSnapshot:
    """Snapshots capture the inventory at a point in time."""

    def test_create_snapshot(self):
        inv = ResourceInventory(account_id="123456789012", region="us-east-1")
        inv.add_resource(AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="1", region="x"))
        snapshot = ResourceSnapshot.capture(inv)

        assert snapshot.snapshot_id is not None
        assert snapshot.account_id == "123456789012"
        assert snapshot.region == "us-east-1"
        assert snapshot.created_at is not None
        assert len(snapshot.resources) == 1

    def test_snapshot_preserves_inventory_data(self):
        inv = ResourceInventory(account_id="123456789012", region="eu-west-1")
        r = AwsResource(
            resource_id="arn:...:db/mydb",
            resource_type="AWS::RDS::DBInstance",
            account_id="123456789012",
            region="eu-west-1",
            name="mydb",
            public_access=False,
        )
        inv.add_resource(r)
        dep = ResourceDependency(
            parent_id="arn:...:db/mydb",
            child_id="arn:...:sg/sg-db",
            dependency_type="security",
            evidence=EvidenceRecord(source="aws.rds.describe_db_instances"),
        )
        inv.add_dependency(dep)
        snapshot = ResourceSnapshot.capture(inv)

        assert len(snapshot.resources) == 1
        assert snapshot.resources["arn:...:db/mydb"].name == "mydb"
        assert snapshot.resources["arn:...:db/mydb"].public_access is False
        assert len(snapshot.dependencies) == 1


class TestSnapshotDiff:
    """Diff two snapshots to discover changes."""

    def _make_snapshot(self, account_id: str, resources: list[AwsResource], deps: list[ResourceDependency] | None = None) -> ResourceSnapshot:
        inv = ResourceInventory(account_id=account_id, region="us-east-1")
        for r in resources:
            inv.add_resource(r)
        for d in (deps or []):
            inv.add_dependency(d)
        return ResourceSnapshot.capture(inv)

    def test_diff_detects_added_resources(self):
        old = self._make_snapshot("123456789012", [])
        new = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1"),
        ])

        diff = SnapshotDiff.compute(old, new)
        assert len(diff.added) == 1
        assert "i-1" in diff.added
        assert len(diff.removed) == 0
        assert len(diff.modified) == 0

    def test_diff_detects_removed_resources(self):
        old = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1"),
        ])
        new = self._make_snapshot("123456789012", [])

        diff = SnapshotDiff.compute(old, new)
        assert len(diff.removed) == 1
        assert "i-1" in diff.removed
        assert len(diff.added) == 0

    def test_diff_detects_modified_resources(self):
        old = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1",
                        properties={"state": "stopped"}),
        ])
        new = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1",
                        properties={"state": "running"}),
        ])

        diff = SnapshotDiff.compute(old, new)
        assert len(diff.modified) == 1
        assert "i-1" in diff.modified

    def test_diff_unchanged_resources_not_in_modified(self):
        r = AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1")
        old = self._make_snapshot("123456789012", [r])
        new = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1"),
        ])
        diff = SnapshotDiff.compute(old, new)
        assert len(diff.modified) == 0

    def test_diff_detects_added_dependencies(self):
        old = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1"),
        ])
        new = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1"),
        ], [
            ResourceDependency(parent_id="i-1", child_id="sg-1", dependency_type="security", evidence=EvidenceRecord(source="test")),
        ])
        diff = SnapshotDiff.compute(old, new)
        assert len(diff.added_dependencies) == 1
        assert len(diff.removed_dependencies) == 0

    def test_diff_detects_removed_dependencies(self):
        old = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1"),
        ], [
            ResourceDependency(parent_id="i-1", child_id="sg-1", dependency_type="security", evidence=EvidenceRecord(source="test")),
        ])
        new = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1"),
        ])
        diff = SnapshotDiff.compute(old, new)
        assert len(diff.removed_dependencies) == 1

    def test_diff_has_changes_detects_all_categories(self):
        old = self._make_snapshot("123456789012", [])
        new = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1"),
        ])
        diff = SnapshotDiff.compute(old, new)
        assert diff.has_changes() is True

        no_diff = SnapshotDiff.compute(new, new)
        assert no_diff.has_changes() is False

    def test_diff_summary(self):
        old = self._make_snapshot("123456789012", [])
        new = self._make_snapshot("123456789012", [
            AwsResource(resource_id="i-1", resource_type="AWS::EC2::Instance", account_id="123456789012", region="us-east-1"),
            AwsResource(resource_id="i-2", resource_type="AWS::S3::Bucket", account_id="123456789012", region="us-east-1"),
        ])
        diff = SnapshotDiff.compute(old, new)
        summary = diff.summary()
        assert summary["added_count"] == 2
        assert summary["removed_count"] == 0
        assert summary["modified_count"] == 0
        assert summary["added_dependencies"] == 0
        assert summary["removed_dependencies"] == 0
        assert summary["has_changes"] is True


class TestInventoryBuilder:
    """The InventoryBuilder orchestrates resource discovery."""

    def test_builder_from_static_data(self):
        from smart_mcp_control_plane.services.aws_inventory.builder import InventoryBuilder

        builder = InventoryBuilder(account_id="123456789012", region="us-east-1")

        ec2_data = [
            {
                "resource_id": "arn:aws:ec2:us-east-1:123456789012:instance/i-abc",
                "resource_type": "AWS::EC2::Instance",
                "name": "web-server-1",
                "properties": {"instance_type": "t3.medium", "state": "running", "private_ip": "10.0.1.10"},
                "tags": {"Environment": "production"},
                "public_access": False,
            }
        ]
        builder.ingest_static("ec2", ec2_data)

        s3_data = [
            {
                "resource_id": "arn:aws:s3:::my-bucket",
                "resource_type": "AWS::S3::Bucket",
                "name": "my-bucket",
                "properties": {"versioning": "Enabled", "encryption": "AES256"},
                "public_access": False,
            }
        ]
        builder.ingest_static("s3", s3_data)

        inv = builder.build()
        assert len(inv.resources) == 2
        assert "arn:aws:ec2:us-east-1:123456789012:instance/i-abc" in inv.resources
        assert "arn:aws:s3:::my-bucket" in inv.resources

    def test_builder_respects_account_and_region(self):
        from smart_mcp_control_plane.services.aws_inventory.builder import InventoryBuilder

        builder = InventoryBuilder(account_id="999999999999", region="eu-west-2")
        builder.ingest_static("ec2", [
            {
                "resource_id": "arn:aws:ec2:eu-west-2:999999999999:instance/i-xyz",
                "resource_type": "AWS::EC2::Instance",
            }
        ])
        inv = builder.build()
        assert inv.account_id == "999999999999"
        assert inv.region == "eu-west-2"

    def test_builder_creates_snapshot(self):
        from smart_mcp_control_plane.services.aws_inventory.builder import InventoryBuilder

        builder = InventoryBuilder(account_id="123456789012", region="us-east-1")
        builder.ingest_static("vpc", [
            {
                "resource_id": "arn:aws:ec2:us-east-1:123456789012:vpc/vpc-abc",
                "resource_type": "AWS::EC2::VPC",
                "name": "main-vpc",
                "properties": {"cidr": "10.0.0.0/16"},
            }
        ])

        snapshot = builder.build_snapshot()
        assert snapshot is not None
        assert snapshot.account_id == "123456789012"
        assert len(snapshot.resources) == 1

    def test_builder_empty_inventory(self):
        from smart_mcp_control_plane.services.aws_inventory.builder import InventoryBuilder

        builder = InventoryBuilder(account_id="123456789012", region="us-east-1")
        inv = builder.build()
        assert len(inv.resources) == 0
        assert len(inv.dependencies) == 0

    def test_builder_ingest_preserves_evidence(self):
        from smart_mcp_control_plane.services.aws_inventory.builder import InventoryBuilder

        builder = InventoryBuilder(account_id="123456789012", region="us-east-1")
        builder.ingest_static("ec2", [
            {
                "resource_id": "arn:aws:ec2:us-east-1:123456789012:instance/i-abc",
                "resource_type": "AWS::EC2::Instance",
            }
        ], source="aws.ec2.describe_instances")

        inv = builder.build()
        r = inv.resources["arn:aws:ec2:us-east-1:123456789012:instance/i-abc"]
        assert len(r.evidence) == 1
        assert r.evidence[0].source == "aws.ec2.describe_instances"


class TestDependencyGraph:
    """Build a dependency graph from discovered relationships."""

    def test_graph_from_vpc_ec2_relationship(self):
        from smart_mcp_control_plane.services.aws_inventory.graphs import DependencyGraph

        graph = DependencyGraph()
        graph.add_edge(
            parent_id="i-abc",
            child_id="vpc-main",
            dependency_type=ResourceDependencyType.NETWORK,
            evidence=EvidenceRecord(source="aws.ec2.describe_instances"),
        )
        graph.add_edge(
            parent_id="i-abc",
            child_id="sg-web",
            dependency_type=ResourceDependencyType.SECURITY,
            evidence=EvidenceRecord(source="aws.ec2.describe_instances"),
        )

        deps = graph.edges()
        assert len(deps) == 2

    def test_graph_neighbors(self):
        from smart_mcp_control_plane.services.aws_inventory.graphs import DependencyGraph

        graph = DependencyGraph()
        graph.add_edge("i-abc", "sg-1", ResourceDependencyType.SECURITY, EvidenceRecord(source="test"))
        graph.add_edge("i-abc", "subnet-1", ResourceDependencyType.NETWORK, EvidenceRecord(source="test"))
        graph.add_edge("i-def", "sg-1", ResourceDependencyType.SECURITY, EvidenceRecord(source="test"))

        neighbors = graph.neighbors_of("i-abc")
        assert len(neighbors) == 2
        assert "sg-1" in neighbors
        assert "subnet-1" in neighbors

    def test_graph_empty(self):
        from smart_mcp_control_plane.services.aws_inventory.graphs import DependencyGraph

        graph = DependencyGraph()
        assert len(graph.edges()) == 0
        assert graph.neighbors_of("nonexistent") == []

    def test_graph_serialize_to_inventory_dependencies(self):
        from smart_mcp_control_plane.services.aws_inventory.graphs import DependencyGraph
        from smart_mcp_control_plane.services.aws_inventory.builder import InventoryBuilder

        graph = DependencyGraph()
        graph.add_edge("i-abc", "sg-web", ResourceDependencyType.SECURITY, EvidenceRecord(source="aws.ec2"))

        builder = InventoryBuilder(account_id="123456789012", region="us-east-1")
        builder.ingest_static("ec2", [
            {"resource_id": "i-abc", "resource_type": "AWS::EC2::Instance"},
        ])
        builder.ingest_static("sg", [
            {"resource_id": "sg-web", "resource_type": "AWS::EC2::SecurityGroup"},
        ])
        builder.apply_dependency_graph(graph)

        inv = builder.build()
        assert len(inv.dependencies) == 1
        assert inv.dependencies[0].parent_id == "i-abc"
        assert inv.dependencies[0].child_id == "sg-web"

    def test_graph_upstream_dependencies(self):
        from smart_mcp_control_plane.services.aws_inventory.graphs import DependencyGraph

        graph = DependencyGraph()
        graph.add_edge("alb", "i-1", ResourceDependencyType.NETWORK, EvidenceRecord(source="test"))
        graph.add_edge("alb", "i-2", ResourceDependencyType.NETWORK, EvidenceRecord(source="test"))

        upstream = graph.upstream_of("i-1")
        assert len(upstream) == 1
        assert upstream[0].parent_id == "alb"

    def test_graph_downstream_dependencies(self):
        from smart_mcp_control_plane.services.aws_inventory.graphs import DependencyGraph

        graph = DependencyGraph()
        graph.add_edge("i-1", "sg-1", ResourceDependencyType.SECURITY, EvidenceRecord(source="test"))
        graph.add_edge("i-1", "subnet-1", ResourceDependencyType.NETWORK, EvidenceRecord(source="test"))

        downstream = graph.downstream_of("i-1")
        assert len(downstream) == 2


class TestAllResourceTypes:
    """Verify that all required AWS resource types are supported."""

    REQUIRED_TYPES = [
        "AWS::EC2::VPC",
        "AWS::EC2::Instance",
        "AWS::ECS::Cluster",
        "AWS::ECS::Service",
        "AWS::Lambda::Function",
        "AWS::RDS::DBInstance",
        "AWS::ElastiCache::Cluster",
        "AWS::S3::Bucket",
        "AWS::CloudFront::Distribution",
        "AWS::ElasticLoadBalancingV2::LoadBalancer",
        "AWS::ApiGateway::RestApi",
        "AWS::IAM::Role",
        "AWS::EC2::SecurityGroup",
        "AWS::Route53::HostedZone",
        "AWS::SecretsManager::Secret",
        "AWS::CloudWatch::Alarm",
    ]

    def test_all_required_resource_types_can_be_constructed(self):
        for resource_type in self.REQUIRED_TYPES:
            r = AwsResource(
                resource_id=f"test-id-{resource_type.replace('::', '-')}",
                resource_type=resource_type,
                account_id="123456789012",
                region="us-east-1",
                evidence=[
                    EvidenceRecord(
                        source=f"aws.{resource_type.split('::')[1].lower()}.discovery",
                    )
                ],
            )
            assert r.resource_type == resource_type
            assert len(r.evidence) == 1
            assert r.evidence[0].source is not None
            assert r.evidence[0].timestamp is not None
