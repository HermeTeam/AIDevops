---
name: cloudops-agent-ops
description: This skill should be used when working on CloudOps, provider-aware cloud operations, AWS or Yandex Cloud planning, autoscaling, quotas, disaster recovery, GitOps, drift control, or AI-agent-safe infrastructure changes.
---

# CloudOps agent ops

## Purpose

Guide cloud operations for Smart MCP and related systems through provider-aware, policy-driven, plan-first workflows.

Load `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md` for deeper context when detailed rationale or source expansion is needed.

## Use this skill when

- Plan or review AWS or Yandex Cloud architecture and operations.
- Design autoscaling, DR, quota, budget, or environment isolation rules.
- Review IaC/GitOps operating models.
- Define safe agent access to cloud tooling.

## Operating model

1. Determine provider, environment, workload type, budget, and recovery tier.
2. Separate `observe`, `plan`, `review`, and `apply-with-approval` paths.
3. Prefer IaC + PR + plan over console mutation.
4. Validate quotas, headroom, cost delta, and DR implications before rollout.
5. Record provider-aware risk, rollback, and approval data in the artifact bundle.

## SmartMCP integration

Use the `smartmcp` MCP server to request a scoped Tool Capsule for every cloud infrastructure task.

1. Call `tools/list` — SmartMCP returns only the `getMoreContext` tool with a `context_request_id`.
2. Call `getMoreContext(context_request_id, task_description)` — describe the provider (AWS, Yandex Cloud, etc.), workload, environment, budget, and mode.
3. SmartMCP creates a session Tool Capsule: planning, IaC, cost, and security tools are selected; `apply`, `delete`, `iam.write` are hidden.
4. Work within the capsule. Every cloud mutation requires explicit confirmation or approval. Provider-aware routing prevents silent AWS fallback.
5. Every new `tools/list` resets the flow and requires fresh context.

SmartMCP defaults for this domain:
- `plan-only` by default; `apply` is a separate governance workflow.
- Provider profiles and capability maps drive tool selection.
- `artifact bundle` includes quota check, cost delta, DR note, and rollback note.
- Short-lived credentials per task and scope.

When the `smartmcp` server is available, use `smartmcp__getMoreContext`. Otherwise describe the task in natural language.

## Best practices

- Separate prod/non-prod trust zones and identities.
- Keep infrastructure in Terraform/OpenTofu or equivalent declarative form.
- Use PR-first or GitOps-first change flow.
- Use short-lived credentials through OIDC or workload identity.
- Scale on SLO-aware signals, not only CPU.
- Validate quotas and budgets before rollout.
- Define RTO/RPO per workload and rehearse restore/failover.
- Build provider-specific golden paths for common workloads.
- Track drift and reconcile it through reviewable changes.

## AI-agent guardrails

- Expose only the minimum cloud tool surface for the current task.
- Block silent provider fallback.
- Distinguish cloud resource cost from agent run cost.
- Keep `apply` separate from `plan` with explicit approval.
- Log provider, environment scope, cost delta, and rollback references.

## Smart MCP defaults

- Use provider profiles and capability maps.
- Keep `plan-only` as default.
- Include quota check, cost delta, DR note, and rollback note in cloud artifacts.
- Bind provider-aware policy to the capsule, not to free-form prompt text.

## Deliverables

- Provider-aware cloud plan.
- Cost, quota, DR, and rollback summary.
- Environment isolation and credential scope matrix.
- Approved mutation boundary definition.

## References

- `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md`
- OpenGitOps principles
- AWS Well-Architected operational excellence and reliability pillars
- Yandex Cloud instance groups and security groups documentation
