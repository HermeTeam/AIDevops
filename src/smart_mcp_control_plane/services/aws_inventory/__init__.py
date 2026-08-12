"""
AWS Resource Inventory and Evidence Graph.

Provides:
- Unified AwsResource model for all AWS resource types
- Evidence tracking (source + timestamp) for every fact
- Resource dependency graph construction and traversal
- Snapshot capture and diff-based drift detection
- Discovery collectors for VPC, EC2, ECS, Lambda, RDS, ElastiCache,
  S3, CloudFront, ALB/NLB, API Gateway, IAM, Security Groups, Route53,
  Secrets Manager, and CloudWatch
"""

from smart_mcp_control_plane.services.aws_inventory.models import (
    AwsResource,
    EvidenceRecord,
    PublicAccessCategory,
    ResourceDependency,
    ResourceDependencyType,
    ResourceInventory,
    ResourceSnapshot,
    SnapshotDiff,
)
from smart_mcp_control_plane.services.aws_inventory.builder import InventoryBuilder
from smart_mcp_control_plane.services.aws_inventory.graphs import DependencyGraph

__all__ = [
    "AwsResource",
    "EvidenceRecord",
    "PublicAccessCategory",
    "ResourceDependency",
    "ResourceDependencyType",
    "ResourceInventory",
    "ResourceSnapshot",
    "SnapshotDiff",
    "InventoryBuilder",
    "DependencyGraph",
]