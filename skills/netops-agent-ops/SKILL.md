---
name: netops-agent-ops
description: This skill should be used when working on NetOps, networking as code, load balancers, ingress or egress policy, routes, peering, segmentation, DNS, reachability validation, or AI-agent-safe network changes.
---

# NetOps agent ops

## Purpose

Guide network operations through intent-driven, policy-validated, provider-aware workflows instead of ad hoc CLI mutation.

Load `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md` for deeper context when detailed rationale or source expansion is needed.

## Use this skill when

- Plan or review VPC/VNet, routes, peering, gateways, LB, DNS, or security groups.
- Design ingress/egress policy and segmentation.
- Define approval rules for public exposure or route changes.
- Assess safe AI-agent interaction with network tooling.

## Operating model

1. Express requested outcome as network intent.
2. Translate intent through deterministic policy into provider primitives.
3. Validate reachability, exposure delta, blast radius, and rollback path before execution.
4. Prefer typed tools and schemas over free-form CLI/SSH.
5. Gate public exposure and broader network reach with explicit approval.

## SmartMCP integration

Use the `smartmcp` MCP server to request a scoped Tool Capsule for network operations — observing, planning, validating, and changing network resources.

1. Call `tools/list` — SmartMCP returns only the `getMoreContext` tool with a `context_request_id`.
2. Call `getMoreContext(context_request_id, task_description)` — describe the network intent, provider, affected resources, and desired outcome.
3. SmartMCP creates a session Tool Capsule with network capsules: `network.observe`, `network.plan`, `network.validate` are exposed; `network.change`, public exposure, and route mutation are gated.
4. Work within the capsule. Any network change requires validation bundle and approval; free-form CLI/SSH tools are blocked by default.
5. Every new `tools/list` resets the flow and requires fresh context.

SmartMCP defaults for this domain:
- `observe` and `plan` by default.
- `public_endpoint.create`, `route_table.change`, `peering`, `TLS termination` require explicit approval classes.
- Provider-aware guardrails for AWS and Yandex Cloud network primitives.
- Every network change logs affected CIDRs, exposure diff, and blast radius.

When the `smartmcp` server is available, use `smartmcp__getMoreContext`. Otherwise describe the task in natural language.

## Best practices

- Keep network resources in versioned IaC.
- Separate intent, policy, and implementation layers.
- Prefer model-driven networking interfaces where possible.
- Build zero-trust segmentation by identity and workload role.
- Treat load balancing as part of network operations.
- Run continuous network validation and drift checks.
- Keep flow logs and streaming telemetry enabled.
- Restrict outbound egress with explicit allowlists.

## AI-agent guardrails

- Block free-form network mutation by default.
- Require validation bundles for any route, exposure, or LB change.
- Treat tool descriptions and schemas as not automatically trusted.
- Log affected CIDRs, public exposure before/after, and blast radius class.

## Smart MCP defaults

- Use dedicated network capsules: `observe`, `plan`, `validate`, `change`.
- Require approval classes for public endpoint creation, broader CIDR, route change, peering, and TLS termination.
- Keep rollback evidence mandatory.

## Deliverables

- Network intent summary.
- Validation and blast-radius report.
- Exposure diff and rollback note.
- Approval class recommendation.

## References

- `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md`
- RFC 9315 on intent-based networking
- OpenConfig
- Open Policy Agent documentation
- AWS ALB documentation
- Yandex Cloud networking and ALB/security group docs
