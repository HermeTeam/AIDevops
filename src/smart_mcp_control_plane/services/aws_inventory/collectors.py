"""
AWS Resource Discovery Collectors.

Each collector discovers resources of a specific type from AWS.
Collectors are designed to work with either:
- A real boto3 session (when AWS credentials are available)
- Static/pre-collected data (for testing and offline analysis)

Every collected resource carries evidence with source and timestamp.
"""

from __future__ import annotations

from datetime import datetime, UTC
from typing import Any, Protocol

from smart_mcp_control_plane.services.aws_inventory.models import (
    AwsResource,
    EvidenceRecord,
)
from smart_mcp_control_plane.services.aws_inventory.builder import compute_response_hash


def _utc_now() -> datetime:
    return datetime.now(UTC)


class CollectorProtocol(Protocol):
    """Protocol for AWS resource collectors."""

    def collect(self, session: Any) -> list[AwsResource]:
        """Discover resources using an AWS session and return normalized AwsResource instances."""
        ...


def _make_resource(
    resource_id: str,
    resource_type: str,
    account_id: str,
    region: str,
    *,
    name: str = "",
    properties: dict[str, Any] | None = None,
    tags: dict[str, str] | None = None,
    public_access: bool = False,
    source: str,
    raw_response: dict[str, Any] | None = None,
) -> AwsResource:
    """Create an AwsResource with proper evidence tracking."""
    evidence = EvidenceRecord(
        source=source,
        timestamp=_utc_now(),
    )
    if raw_response:
        evidence.raw_response_hash = compute_response_hash(raw_response)

    return AwsResource(
        resource_id=resource_id,
        resource_type=resource_type,
        name=name,
        account_id=account_id,
        region=region,
        properties=properties or {},
        tags=tags or {},
        public_access=public_access,
        evidence=[evidence],
    )


def collect_vpcs(
    account_id: str,
    region: str,
    vpcs_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect VPC resources from pre-fetched describe_vpcs data."""
    resources: list[AwsResource] = []
    source = "aws.ec2.describe_vpcs"
    for vpc in vpcs_data:
        vpc_id = vpc.get("VpcId", vpc.get("vpc_id", ""))
        if not vpc_id:
            continue
        tags = _extract_tags(vpc.get("Tags", []))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:ec2:{region}:{account_id}:vpc/{vpc_id}",
                resource_type="AWS::EC2::VPC",
                account_id=account_id,
                region=region,
                name=tags.get("Name", vpc_id),
                properties={
                    "cidr": vpc.get("CidrBlock", vpc.get("cidr", "")),
                    "is_default": vpc.get("IsDefault", vpc.get("is_default", False)),
                },
                tags=tags,
                public_access=False,
                source=source,
                raw_response=vpc,
            )
        )
    return resources


def collect_ec2_instances(
    account_id: str,
    region: str,
    instances_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect EC2 instance resources from pre-fetched describe_instances data."""
    resources: list[AwsResource] = []
    source = "aws.ec2.describe_instances"
    for inst in instances_data:
        instance_id = inst.get("InstanceId", inst.get("instance_id", ""))
        if not instance_id:
            continue
        tags = _extract_tags(inst.get("Tags", []))
        public_ip = bool(inst.get("PublicIpAddress") or inst.get("public_ip"))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:ec2:{region}:{account_id}:instance/{instance_id}",
                resource_type="AWS::EC2::Instance",
                account_id=account_id,
                region=region,
                name=tags.get("Name", instance_id),
                properties={
                    "instance_type": inst.get("InstanceType", inst.get("instance_type", "")),
                    "state": inst.get("State", {}).get("Name", "") if isinstance(inst.get("State"), dict) else inst.get("state", ""),
                    "private_ip": inst.get("PrivateIpAddress", inst.get("private_ip", "")),
                    "public_ip": public_ip,
                    "vpc_id": inst.get("VpcId", inst.get("vpc_id", "")),
                    "subnet_id": inst.get("SubnetId", inst.get("subnet_id", "")),
                    "security_group_ids": _extract_sg_ids(inst),
                    "iam_instance_profile": _extract_iam_profile(inst),
                },
                tags=tags,
                public_access=public_ip,
                source=source,
                raw_response=inst,
            )
        )
    return resources


def collect_security_groups(
    account_id: str,
    region: str,
    sgs_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect security group resources."""
    resources: list[AwsResource] = []
    source = "aws.ec2.describe_security_groups"
    for sg in sgs_data:
        sg_id = sg.get("GroupId", sg.get("group_id", ""))
        if not sg_id:
            continue
        tags = _extract_tags(sg.get("Tags", []))
        public = _sg_has_public_access(sg)
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:ec2:{region}:{account_id}:security-group/{sg_id}",
                resource_type="AWS::EC2::SecurityGroup",
                account_id=account_id,
                region=region,
                name=tags.get("Name", sg.get("GroupName", sg_id)),
                properties={
                    "group_name": sg.get("GroupName", sg.get("group_name", "")),
                    "description": sg.get("Description", sg.get("description", "")),
                    "vpc_id": sg.get("VpcId", sg.get("vpc_id", "")),
                    "ingress_rules_count": len(sg.get("IpPermissions", sg.get("ip_permissions", []))),
                },
                tags=tags,
                public_access=public,
                source=source,
                raw_response=sg,
            )
        )
    return resources


def collect_s3_buckets(
    account_id: str,
    region: str,
    buckets_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect S3 bucket resources."""
    resources: list[AwsResource] = []
    source = "aws.s3.list_buckets"
    for bucket in buckets_data:
        bucket_name = bucket.get("Name", bucket.get("name", ""))
        if not bucket_name:
            continue
        public = bucket.get("public_access", bucket.get("PublicAccessBlockConfiguration", {}).get("BlockPublicAcls", True) is False)
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:s3:::{bucket_name}",
                resource_type="AWS::S3::Bucket",
                account_id=account_id,
                region=bucket.get("region", region),
                name=bucket_name,
                properties={
                    "creation_date": str(bucket.get("CreationDate", bucket.get("creation_date", ""))),
                    "versioning": bucket.get("Versioning", bucket.get("versioning", "")),
                    "encryption": bucket.get("Encryption", bucket.get("encryption", "")),
                },
                tags=bucket.get("Tags", bucket.get("tags", {})),
                public_access=public,
                source=source,
                raw_response=bucket,
            )
        )
    return resources


def collect_rds_instances(
    account_id: str,
    region: str,
    instances_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect RDS DB instance resources."""
    resources: list[AwsResource] = []
    source = "aws.rds.describe_db_instances"
    for inst in instances_data:
        db_id = inst.get("DBInstanceIdentifier", inst.get("db_instance_identifier", ""))
        if not db_id:
            continue
        tags = _extract_tags(inst.get("TagList", inst.get("tags", [])))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:rds:{region}:{account_id}:db/{db_id}",
                resource_type="AWS::RDS::DBInstance",
                account_id=account_id,
                region=region,
                name=db_id,
                properties={
                    "engine": inst.get("Engine", inst.get("engine", "")),
                    "engine_version": inst.get("EngineVersion", inst.get("engine_version", "")),
                    "db_instance_class": inst.get("DBInstanceClass", inst.get("db_instance_class", "")),
                    "storage": inst.get("AllocatedStorage", inst.get("allocated_storage", 0)),
                    "publicly_accessible": inst.get("PubliclyAccessible", inst.get("publicly_accessible", False)),
                    "vpc_id": inst.get("VpcId", inst.get("vpc_id", "")),
                    "vpc_security_group_ids": _extract_vpc_sg_ids(inst),
                    "db_subnet_group": inst.get("DBSubnetGroup", {}).get("DBSubnetGroupName", "") if isinstance(inst.get("DBSubnetGroup"), dict) else inst.get("db_subnet_group", ""),
                    "master_user_secret_arn": inst.get("MasterUserSecret", {}).get("SecretArn", "") if isinstance(inst.get("MasterUserSecret"), dict) else "",
                },
                tags=tags,
                public_access=inst.get("PubliclyAccessible", inst.get("publicly_accessible", False)),
                source=source,
                raw_response=inst,
            )
        )
    return resources


def collect_lambda_functions(
    account_id: str,
    region: str,
    functions_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect Lambda function resources."""
    resources: list[AwsResource] = []
    source = "aws.lambda.list_functions"
    for fn in functions_data:
        fn_name = fn.get("FunctionName", fn.get("function_name", ""))
        if not fn_name:
            continue
        tags = fn.get("Tags", fn.get("tags", {}))
        vpc_config = fn.get("VpcConfig", fn.get("vpc_config", {})) or {}
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:lambda:{region}:{account_id}:function:{fn_name}",
                resource_type="AWS::Lambda::Function",
                account_id=account_id,
                region=region,
                name=fn_name,
                properties={
                    "runtime": fn.get("Runtime", fn.get("runtime", "")),
                    "handler": fn.get("Handler", fn.get("handler", "")),
                    "memory_size": fn.get("MemorySize", fn.get("memory_size", 0)),
                    "timeout": fn.get("Timeout", fn.get("timeout", 0)),
                    "role_arn": fn.get("Role", fn.get("role_arn", "")),
                    "vpc_id": vpc_config.get("VpcId", ""),
                    "vpc_security_group_ids": vpc_config.get("SecurityGroupIds", vpc_config.get("security_group_ids", [])),
                    "vpc_subnet_ids": vpc_config.get("SubnetIds", vpc_config.get("subnet_ids", [])),
                    "environment_variables": fn.get("Environment", {}).get("Variables", {}) if isinstance(fn.get("Environment"), dict) else fn.get("environment_variables", {}),
                },
                tags=tags,
                public_access=False,
                source=source,
                raw_response=fn,
            )
        )
    return resources


def collect_ecs_clusters(
    account_id: str,
    region: str,
    clusters_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect ECS cluster resources."""
    resources: list[AwsResource] = []
    source = "aws.ecs.describe_clusters"
    for cluster in clusters_data:
        cluster_name = cluster.get("clusterName", cluster.get("cluster_name", ""))
        if not cluster_name:
            continue
        tags = _extract_tags(cluster.get("tags", []))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:ecs:{region}:{account_id}:cluster/{cluster_name}",
                resource_type="AWS::ECS::Cluster",
                account_id=account_id,
                region=region,
                name=cluster_name,
                properties={
                    "status": cluster.get("status", ""),
                    "running_tasks_count": cluster.get("runningTasksCount", cluster.get("running_tasks_count", 0)),
                    "pending_tasks_count": cluster.get("pendingTasksCount", cluster.get("pending_tasks_count", 0)),
                    "active_services_count": cluster.get("activeServicesCount", cluster.get("active_services_count", 0)),
                },
                tags=tags,
                public_access=False,
                source=source,
                raw_response=cluster,
            )
        )
    return resources


def collect_ecs_services(
    account_id: str,
    region: str,
    services_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect ECS service resources."""
    resources: list[AwsResource] = []
    source = "aws.ecs.describe_services"
    for svc in services_data:
        svc_name = svc.get("serviceName", svc.get("service_name", ""))
        if not svc_name:
            continue
        tags = _extract_tags(svc.get("tags", []))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:ecs:{region}:{account_id}:service/{svc.get('cluster_name', '')}/{svc_name}",
                resource_type="AWS::ECS::Service",
                account_id=account_id,
                region=region,
                name=svc_name,
                properties={
                    "status": svc.get("status", ""),
                    "desired_count": svc.get("desiredCount", svc.get("desired_count", 0)),
                    "running_count": svc.get("runningCount", svc.get("running_count", 0)),
                    "launch_type": svc.get("launchType", svc.get("launch_type", "")),
                    "cluster_arn": svc.get("clusterArn", svc.get("cluster_arn", "")),
                    "task_role_arn": svc.get("taskRoleArn", svc.get("task_role_arn", "")),
                    "network_configuration": svc.get("networkConfiguration", svc.get("network_configuration", {})),
                },
                tags=tags,
                public_access=False,
                source=source,
                raw_response=svc,
            )
        )
    return resources


def collect_load_balancers(
    account_id: str,
    region: str,
    lbs_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect ALB/NLB resources."""
    resources: list[AwsResource] = []
    source = "aws.elbv2.describe_load_balancers"
    for lb in lbs_data:
        lb_arn = lb.get("LoadBalancerArn", lb.get("load_balancer_arn", ""))
        lb_name = lb.get("LoadBalancerName", lb.get("load_balancer_name", ""))
        if not lb_arn and not lb_name:
            continue
        lb_id = lb_arn or lb_name
        tags = _extract_tags(lb.get("Tags", []))
        lb_type = lb.get("Type", lb.get("type", "application"))
        resources.append(
            _make_resource(
                resource_id=lb_arn or f"arn:aws:elasticloadbalancing:{region}:{account_id}:loadbalancer/{lb_type}/{lb_name}",
                resource_type="AWS::ElasticLoadBalancingV2::LoadBalancer",
                account_id=account_id,
                region=region,
                name=lb_name,
                properties={
                    "dns_name": lb.get("DNSName", lb.get("dns_name", "")),
                    "scheme": lb.get("Scheme", lb.get("scheme", "")),
                    "type": lb_type,
                    "vpc_id": lb.get("VpcId", lb.get("vpc_id", "")),
                    "state": lb.get("State", {}).get("Code", "") if isinstance(lb.get("State"), dict) else lb.get("state", ""),
                    "security_groups": lb.get("SecurityGroups", lb.get("security_groups", [])),
                    "target_group_arns": lb.get("target_group_arns", []),
                },
                tags=tags,
                public_access=lb.get("Scheme", lb.get("scheme", "")) == "internet-facing",
                source=source,
                raw_response=lb,
            )
        )
    return resources


def collect_cloudfront_distributions(
    account_id: str,
    distributions_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect CloudFront distribution resources."""
    resources: list[AwsResource] = []
    source = "aws.cloudfront.list_distributions"
    for dist in distributions_data:
        dist_id = dist.get("Id", dist.get("id", ""))
        if not dist_id:
            continue
        tags = dist.get("Tags", {}).get("Items", []) if isinstance(dist.get("Tags"), dict) else dist.get("tags", {})
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:cloudfront::{account_id}:distribution/{dist_id}",
                resource_type="AWS::CloudFront::Distribution",
                account_id=account_id,
                region="us-east-1",
                name=dist.get("DomainName", dist.get("domain_name", dist_id)),
                properties={
                    "domain_name": dist.get("DomainName", dist.get("domain_name", "")),
                    "status": dist.get("Status", dist.get("status", "")),
                    "enabled": dist.get("Enabled", dist.get("enabled", True)),
                    "origins": dist.get("Origins", {}).get("Items", []) if isinstance(dist.get("Origins"), dict) else dist.get("origins", []),
                    "viewer_certificate": dist.get("ViewerCertificate", dist.get("viewer_certificate", {})),
                },
                tags=_extract_tags(tags if isinstance(tags, list) else []),
                public_access=True,
                source=source,
                raw_response=dist,
            )
        )
    return resources


def collect_api_gateways(
    account_id: str,
    region: str,
    apis_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect API Gateway REST API resources."""
    resources: list[AwsResource] = []
    source = "aws.apigateway.get_rest_apis"
    for api in apis_data:
        api_id = api.get("id", api.get("restApiId", ""))
        api_name = api.get("name", api.get("Name", ""))
        if not api_id:
            continue
        tags = api.get("tags", api.get("Tags", {}))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:apigateway:{region}::/restapis/{api_id}",
                resource_type="AWS::ApiGateway::RestApi",
                account_id=account_id,
                region=region,
                name=api_name,
                properties={
                    "description": api.get("description", api.get("Description", "")),
                    "endpoint_types": api.get("endpointConfiguration", {}).get("types", []) if isinstance(api.get("endpointConfiguration"), dict) else [],
                    "lambda_integrations": api.get("lambda_integrations", []),
                    "vpc_links": api.get("vpc_links", []),
                },
                tags=tags if isinstance(tags, dict) else {},
                public_access=True,
                source=source,
                raw_response=api,
            )
        )
    return resources


def collect_iam_roles(
    account_id: str,
    roles_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect IAM role resources."""
    resources: list[AwsResource] = []
    source = "aws.iam.list_roles"
    for role in roles_data:
        role_name = role.get("RoleName", role.get("role_name", ""))
        if not role_name:
            continue
        tags = _extract_tags(role.get("Tags", role.get("tags", [])))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:iam::{account_id}:role/{role_name}",
                resource_type="AWS::IAM::Role",
                account_id=account_id,
                region="us-east-1",
                name=role_name,
                properties={
                    "path": role.get("Path", role.get("path", "/")),
                    "description": role.get("Description", role.get("description", "")),
                    "create_date": str(role.get("CreateDate", role.get("create_date", ""))),
                },
                tags=tags,
                public_access=False,
                source=source,
                raw_response=role,
            )
        )
    return resources


def collect_route53_zones(
    account_id: str,
    zones_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect Route53 hosted zone resources."""
    resources: list[AwsResource] = []
    source = "aws.route53.list_hosted_zones"
    for zone in zones_data:
        zone_id = zone.get("Id", zone.get("id", ""))
        zone_name = zone.get("Name", zone.get("name", ""))
        if not zone_id:
            continue
        clean_id = zone_id.replace("/hostedzone/", "")
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:route53:::hostedzone/{clean_id}",
                resource_type="AWS::Route53::HostedZone",
                account_id=account_id,
                region="us-east-1",
                name=zone_name.rstrip("."),
                properties={
                    "private_zone": zone.get("Config", {}).get("PrivateZone", False) if isinstance(zone.get("Config"), dict) else zone.get("private_zone", False),
                    "resource_record_set_count": zone.get("ResourceRecordSetCount", zone.get("resource_record_set_count", 0)),
                    "records": zone.get("records", []),
                },
                public_access=not (zone.get("Config", {}).get("PrivateZone", False) if isinstance(zone.get("Config"), dict) else zone.get("private_zone", True)),
                source=source,
                raw_response=zone,
            )
        )
    return resources


def collect_secrets(
    account_id: str,
    region: str,
    secrets_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect Secrets Manager secret resources (metadata only, no values)."""
    resources: list[AwsResource] = []
    source = "aws.secretsmanager.list_secrets"
    for secret in secrets_data:
        secret_name = secret.get("Name", secret.get("name", ""))
        if not secret_name:
            continue
        tags = _extract_tags(secret.get("Tags", secret.get("tags", [])))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:secretsmanager:{region}:{account_id}:secret:{secret_name}",
                resource_type="AWS::SecretsManager::Secret",
                account_id=account_id,
                region=region,
                name=secret_name,
                properties={
                    "description": secret.get("Description", secret.get("description", "")),
                    "rotation_enabled": secret.get("RotationEnabled", secret.get("rotation_enabled", False)),
                    "last_rotated_date": str(secret.get("LastRotatedDate", secret.get("last_rotated_date", ""))),
                    "last_changed_date": str(secret.get("LastChangedDate", secret.get("last_changed_date", ""))),
                },
                tags=tags,
                public_access=False,
                source=source,
                raw_response=secret,
            )
        )
    return resources


def collect_elasticache_clusters(
    account_id: str,
    region: str,
    clusters_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect ElastiCache cluster resources."""
    resources: list[AwsResource] = []
    source = "aws.elasticache.describe_cache_clusters"
    for cluster in clusters_data:
        cluster_id = cluster.get("CacheClusterId", cluster.get("cache_cluster_id", ""))
        if not cluster_id:
            continue
        tags = _extract_tags(cluster.get("Tags", []))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:elasticache:{region}:{account_id}:cluster/{cluster_id}",
                resource_type="AWS::ElastiCache::Cluster",
                account_id=account_id,
                region=region,
                name=cluster_id,
                properties={
                    "engine": cluster.get("Engine", cluster.get("engine", "")),
                    "engine_version": cluster.get("EngineVersion", cluster.get("engine_version", "")),
                    "cache_node_type": cluster.get("CacheNodeType", cluster.get("cache_node_type", "")),
                    "num_cache_nodes": cluster.get("NumCacheNodes", cluster.get("num_cache_nodes", 0)),
                    "vpc_id": cluster.get("VpcId", cluster.get("vpc_id", "")),
                    "security_group_ids": _extract_cache_sg_ids(cluster),
                },
                tags=tags,
                public_access=False,
                source=source,
                raw_response=cluster,
            )
        )
    return resources


def collect_cloudwatch_alarms(
    account_id: str,
    region: str,
    alarms_data: list[dict[str, Any]],
) -> list[AwsResource]:
    """Collect CloudWatch alarm resources."""
    resources: list[AwsResource] = []
    source = "aws.cloudwatch.describe_alarms"
    for alarm in alarms_data:
        alarm_name = alarm.get("AlarmName", alarm.get("alarm_name", ""))
        if not alarm_name:
            continue
        tags = _extract_tags(alarm.get("Tags", []))
        resources.append(
            _make_resource(
                resource_id=f"arn:aws:cloudwatch:{region}:{account_id}:alarm/{alarm_name}",
                resource_type="AWS::CloudWatch::Alarm",
                account_id=account_id,
                region=region,
                name=alarm_name,
                properties={
                    "metric_name": alarm.get("MetricName", alarm.get("metric_name", "")),
                    "namespace": alarm.get("Namespace", alarm.get("namespace", "")),
                    "comparison_operator": alarm.get("ComparisonOperator", alarm.get("comparison_operator", "")),
                    "threshold": alarm.get("Threshold", alarm.get("threshold", 0.0)),
                    "dimensions": alarm.get("Dimensions", alarm.get("dimensions", [])),
                    "state_value": alarm.get("StateValue", alarm.get("state_value", "")),
                },
                tags=tags,
                public_access=False,
                source=source,
                raw_response=alarm,
            )
        )
    return resources


def _extract_tags(tags_list: list[dict[str, Any]]) -> dict[str, str]:
    """Convert AWS Tags list [{Key: k, Value: v}] to dict {k: v}."""
    result: dict[str, str] = {}
    for tag in tags_list:
        key = tag.get("Key", tag.get("key", ""))
        value = tag.get("Value", tag.get("value", ""))
        if key:
            result[key] = str(value)
    return result


def _extract_sg_ids(inst: dict[str, Any]) -> list[str]:
    sgs = inst.get("SecurityGroups", inst.get("security_groups", []))
    result: list[str] = []
    for sg in sgs:
        sg_id = sg.get("GroupId", sg.get("group_id", ""))
        if sg_id:
            result.append(sg_id)
    return result


def _extract_vpc_sg_ids(inst: dict[str, Any]) -> list[str]:
    sgs = inst.get("VpcSecurityGroups", inst.get("vpc_security_groups", []))
    result: list[str] = []
    for sg in sgs:
        sg_id = sg.get("VpcSecurityGroupId", sg.get("vpc_security_group_id", ""))
        if sg_id:
            result.append(sg_id)
    return result


def _extract_cache_sg_ids(cluster: dict[str, Any]) -> list[str]:
    sgs = cluster.get("SecurityGroups", cluster.get("security_groups", []))
    result: list[str] = []
    for sg in sgs:
        sg_id = sg.get("SecurityGroupId", sg.get("security_group_id", ""))
        if sg_id:
            result.append(sg_id)
    return result


def _extract_iam_profile(inst: dict[str, Any]) -> str:
    profile = inst.get("IamInstanceProfile", inst.get("iam_instance_profile", {}))
    if isinstance(profile, dict):
        return profile.get("Arn", profile.get("arn", ""))
    return ""


def _sg_has_public_access(sg: dict[str, Any]) -> bool:
    permissions = sg.get("IpPermissions", sg.get("ip_permissions", []))
    for perm in permissions:
        for ip_range in perm.get("IpRanges", perm.get("ip_ranges", [])):
            if ip_range.get("CidrIp", ip_range.get("cidr_ip", "")) == "0.0.0.0/0":
                return True
        for ipv6_range in perm.get("Ipv6Ranges", perm.get("ipv6_ranges", [])):
            if ipv6_range.get("CidrIpv6", ipv6_range.get("cidr_ipv6", "")) == "::/0":
                return True
    return False
