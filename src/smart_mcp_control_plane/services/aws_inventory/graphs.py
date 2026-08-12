"""
Dependency graph construction for AWS resources.

Builds a directed graph from discovered resource relationships,
supporting traversal queries (upstream/downstream) and serialization
into inventory-level dependencies.
"""

from __future__ import annotations

from smart_mcp_control_plane.services.aws_inventory.models import (
    EvidenceRecord,
    ResourceDependency,
    ResourceDependencyType,
)


class DependencyGraph:
    """Directed graph of resource dependencies.

    Edges go from dependent (parent) to dependency (child).
    Example: EC2 instance → Security Group means the instance depends on the SG.
    """

    def __init__(self) -> None:
        self._edges: list[ResourceDependency] = []
        self._forward: dict[str, set[ResourceDependency]] = {}
        self._reverse: dict[str, set[ResourceDependency]] = {}

    def add_edge(
        self,
        parent_id: str,
        child_id: str,
        dependency_type: ResourceDependencyType,
        evidence: EvidenceRecord,
    ) -> ResourceDependency:
        """Add a directed edge: parent depends on child."""
        dep = ResourceDependency(
            parent_id=parent_id,
            child_id=child_id,
            dependency_type=dependency_type,
            evidence=evidence,
        )
        for existing in self._edges:
            if existing == dep:
                return existing
        self._edges.append(dep)
        self._forward.setdefault(parent_id, set()).add(dep)
        self._reverse.setdefault(child_id, set()).add(dep)
        return dep

    def edges(self) -> list[ResourceDependency]:
        """Return all edges in the graph."""
        return list(self._edges)

    def neighbors_of(self, resource_id: str) -> list[str]:
        """Return all resources that this resource directly depends on."""
        deps = self._forward.get(resource_id, set())
        return list({d.child_id for d in deps})

    def upstream_of(self, resource_id: str) -> list[ResourceDependency]:
        """Return all resources that depend on this resource."""
        return list(self._reverse.get(resource_id, set()))

    def downstream_of(self, resource_id: str) -> list[ResourceDependency]:
        """Return all resources that this resource depends on."""
        return list(self._forward.get(resource_id, set()))

    @classmethod
    def build_from_ec2_instances(
        cls,
        instances: list[dict],
        evidence_source: str,
    ) -> DependencyGraph:
        """Build a dependency graph from EC2 instance data."""
        graph = cls()
        ev = EvidenceRecord(source=evidence_source)
        for inst in instances:
            inst_id = inst["resource_id"]
            if vpc_id := inst.get("properties", {}).get("vpc_id"):
                graph.add_edge(inst_id, vpc_id, ResourceDependencyType.NETWORK, ev)
            if subnet_id := inst.get("properties", {}).get("subnet_id"):
                graph.add_edge(inst_id, subnet_id, ResourceDependencyType.NETWORK, ev)
            for sg_id in inst.get("properties", {}).get("security_group_ids", []):
                graph.add_edge(inst_id, sg_id, ResourceDependencyType.SECURITY, ev)
            if iam_profile := inst.get("properties", {}).get("iam_instance_profile"):
                graph.add_edge(inst_id, iam_profile, ResourceDependencyType.IAM, ev)
        return graph

    @classmethod
    def build_from_rds_instances(
        cls,
        instances: list[dict],
        evidence_source: str,
    ) -> DependencyGraph:
        """Build a dependency graph from RDS instance data."""
        graph = cls()
        ev = EvidenceRecord(source=evidence_source)
        for inst in instances:
            inst_id = inst["resource_id"]
            if vpc_id := inst.get("properties", {}).get("vpc_id"):
                graph.add_edge(inst_id, vpc_id, ResourceDependencyType.NETWORK, ev)
            for sg_id in inst.get("properties", {}).get("vpc_security_group_ids", []):
                graph.add_edge(inst_id, sg_id, ResourceDependencyType.SECURITY, ev)
            if subnet_group := inst.get("properties", {}).get("db_subnet_group"):
                graph.add_edge(inst_id, subnet_group, ResourceDependencyType.NETWORK, ev)
            if secret_arn := inst.get("properties", {}).get("master_user_secret_arn"):
                secret_id = secret_arn.split(":secret:")[-1] if ":secret:" in secret_arn else secret_arn
                graph.add_edge(inst_id, secret_id, ResourceDependencyType.SECURITY, ev)
        return graph

    @classmethod
    def build_from_load_balancers(
        cls,
        lbs: list[dict],
        evidence_source: str,
    ) -> DependencyGraph:
        """Build a dependency graph from ALB/NLB data."""
        graph = cls()
        ev = EvidenceRecord(source=evidence_source)
        for lb in lbs:
            lb_id = lb["resource_id"]
            if vpc_id := lb.get("properties", {}).get("vpc_id"):
                graph.add_edge(lb_id, vpc_id, ResourceDependencyType.NETWORK, ev)
            for sg_id in lb.get("properties", {}).get("security_groups", []):
                graph.add_edge(lb_id, sg_id, ResourceDependencyType.SECURITY, ev)
            for tg_arn in lb.get("properties", {}).get("target_group_arns", []):
                tg_id = tg_arn.split(":targetgroup/")[-1] if ":targetgroup/" in tg_arn else tg_arn
                graph.add_edge(lb_id, tg_id, ResourceDependencyType.COMPUTE, ev)
        return graph

    @classmethod
    def build_from_lambda_functions(
        cls,
        functions: list[dict],
        evidence_source: str,
    ) -> DependencyGraph:
        """Build a dependency graph from Lambda function data."""
        graph = cls()
        ev = EvidenceRecord(source=evidence_source)
        for fn in functions:
            fn_id = fn["resource_id"]
            if vpc_id := fn.get("properties", {}).get("vpc_id"):
                graph.add_edge(fn_id, vpc_id, ResourceDependencyType.NETWORK, ev)
            for sg_id in fn.get("properties", {}).get("vpc_security_group_ids", []):
                graph.add_edge(fn_id, sg_id, ResourceDependencyType.SECURITY, ev)
            if role_arn := fn.get("properties", {}).get("role_arn"):
                role_id = role_arn.split(":role/")[-1] if ":role/" in role_arn else role_arn
                graph.add_edge(fn_id, role_id, ResourceDependencyType.IAM, ev)
            for env_value in fn.get("properties", {}).get("environment_variables", {}).values():
                if isinstance(env_value, str) and "arn:aws:secretsmanager" in env_value:
                    secret_id = env_value.split(":secret:")[-1] if ":secret:" in env_value else env_value
                    graph.add_edge(fn_id, secret_id, ResourceDependencyType.SECURITY, ev)
        return graph

    @classmethod
    def build_from_ecs_services(
        cls,
        services: list[dict],
        evidence_source: str,
    ) -> DependencyGraph:
        """Build a dependency graph from ECS service data."""
        graph = cls()
        ev = EvidenceRecord(source=evidence_source)
        for svc in services:
            svc_id = svc["resource_id"]
            if cluster_arn := svc.get("properties", {}).get("cluster_arn"):
                cluster_id = cluster_arn.split(":cluster/")[-1] if ":cluster/" in cluster_arn else cluster_arn
                graph.add_edge(svc_id, cluster_id, ResourceDependencyType.COMPUTE, ev)
            for sg_id in svc.get("properties", {}).get("network_configuration", {}).get("security_group_ids", []):
                graph.add_edge(svc_id, sg_id, ResourceDependencyType.SECURITY, ev)
            for subnet_id in svc.get("properties", {}).get("network_configuration", {}).get("subnet_ids", []):
                graph.add_edge(svc_id, subnet_id, ResourceDependencyType.NETWORK, ev)
            if task_role_arn := svc.get("properties", {}).get("task_role_arn"):
                role_id = task_role_arn.split(":role/")[-1] if ":role/" in task_role_arn else task_role_arn
                graph.add_edge(svc_id, role_id, ResourceDependencyType.IAM, ev)
        return graph

    @classmethod
    def build_from_cloudfront_distributions(
        cls,
        distributions: list[dict],
        evidence_source: str,
    ) -> DependencyGraph:
        """Build a dependency graph from CloudFront distribution data."""
        graph = cls()
        ev = EvidenceRecord(source=evidence_source)
        for dist in distributions:
            dist_id = dist["resource_id"]
            for origin in dist.get("properties", {}).get("origins", []):
                if domain := origin.get("domain_name", ""):
                    if ".s3." in domain or ".s3-website" in domain:
                        bucket_name = domain.split(".s3.")[0]
                        graph.add_edge(dist_id, bucket_name, ResourceDependencyType.STORAGE, ev)
                    elif ".elb." in domain:
                        graph.add_edge(dist_id, domain, ResourceDependencyType.COMPUTE, ev)
            if cert_arn := dist.get("properties", {}).get("viewer_certificate", {}).get("acm_certificate_arn"):
                cert_id = cert_arn.split(":certificate/")[-1] if ":certificate/" in cert_arn else cert_arn
                graph.add_edge(dist_id, cert_id, ResourceDependencyType.SECURITY, ev)
        return graph

    @classmethod
    def build_from_api_gateways(
        cls,
        apis: list[dict],
        evidence_source: str,
    ) -> DependencyGraph:
        """Build a dependency graph from API Gateway REST API data."""
        graph = cls()
        ev = EvidenceRecord(source=evidence_source)
        for api in apis:
            api_id = api["resource_id"]
            for integration in api.get("properties", {}).get("lambda_integrations", []):
                graph.add_edge(api_id, integration, ResourceDependencyType.COMPUTE, ev)
            for vpc_link in api.get("properties", {}).get("vpc_links", []):
                graph.add_edge(api_id, vpc_link, ResourceDependencyType.NETWORK, ev)
        return graph

    @classmethod
    def build_from_route53_zones(
        cls,
        zones: list[dict],
        evidence_source: str,
    ) -> DependencyGraph:
        """Build a dependency graph from Route53 hosted zone data."""
        graph = cls()
        ev = EvidenceRecord(source=evidence_source)
        for zone in zones:
            zone_id = zone["resource_id"]
            for record in zone.get("properties", {}).get("records", []):
                target = record.get("value", "")
                if not target:
                    continue
                if ".elb." in target:
                    graph.add_edge(zone_id, target, ResourceDependencyType.DNS, ev)
                elif ".cloudfront.net" in target:
                    graph.add_edge(zone_id, target, ResourceDependencyType.DNS, ev)
                elif ".s3-website" in target:
                    graph.add_edge(zone_id, target, ResourceDependencyType.DNS, ev)
                elif ".execute-api." in target:
                    graph.add_edge(zone_id, target, ResourceDependencyType.DNS, ev)
        return graph

    @classmethod
    def build_from_cloudwatch_alarms(
        cls,
        alarms: list[dict],
        evidence_source: str,
    ) -> DependencyGraph:
        """Build a dependency graph from CloudWatch alarm data."""
        graph = cls()
        ev = EvidenceRecord(source=evidence_source)
        for alarm in alarms:
            alarm_id = alarm["resource_id"]
            for dimension in alarm.get("properties", {}).get("dimensions", []):
                if resource_id := dimension.get("value"):
                    graph.add_edge(alarm_id, resource_id, ResourceDependencyType.DATA, ev)
        return graph
