---
name: bizdevops-agent-ops
description: This skill should be used when working on BizDevOps or BizOps, DORA-to-business KPI linkage, delivery impact on conversion or revenue, rollout guardrails, experimentation governance, or AI-agent-assisted business-aware operations.
---

# BizDevOps agent ops

## Purpose

Connect delivery and operations decisions to business outcomes so that Smart MCP changes are judged not only by technical success, but also by product and economic impact.

Load `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md` for deeper context when detailed rationale or source expansion is needed.

## Use this skill when

- Link DORA metrics to conversion, retention, revenue, or cost-to-serve.
- Design rollout policy tiers for business-critical changes.
- Review experiment safety, release cadence, or business guardrails.
- Assess provider/model routing as a business variable.

## Operating model

1. Define the business hypothesis behind the change.
2. Map technical metrics to business outcome metrics.
3. Keep batch size small enough for attribution and rollback.
4. Separate experiment logic from release control.
5. Use reliability and business guardrails together before scaling traffic.

## SmartMCP integration

Use the `smartmcp` MCP server to request a scoped Tool Capsule for business-aware delivery and operations decisions.

1. Call `tools/list` — SmartMCP returns only the `getMoreContext` tool with a `context_request_id`.
2. Call `getMoreContext(context_request_id, task_description)` — describe the business hypothesis, target metrics, rollout scope, and risk tier.
3. SmartMCP creates a session Tool Capsule: analytics, planning, cost, and rollout tools are selected; production mutation tools are gated.
4. Work within the capsule. Revenue-critical or trust-critical changes require human approval; every decision is traced through audit.
5. Every new `tools/list` resets the flow and requires fresh context.

SmartMCP defaults for this domain:
- `read-only` analytics and `plan-only` by default.
- Policy tiers: `read-only -> plan-only -> simulate -> limited rollout -> approved execute`.
- Experiments, rollout phases, and outcome reviews are first-class objects.
- Audit trail links each run to rollout outcome, SLO impact, and business delta.

When the `smartmcp` server is available, use `smartmcp__getMoreContext`. Otherwise describe the task in natural language.

## Best practices

- Measure DORA at product or service level.
- Link lead time, deploy frequency, failure rate, and recovery time to business KPIs.
- Keep controlled experiments with holdouts or control groups.
- Use phased rollout and progressive delivery for revenue-critical changes.
- Treat error budgets as business pacing constraints.
- Reinvest AI-generated capacity into testing, platform quality, and observability.
- Preserve outcome review after rollout.

## AI-agent guardrails

- Evaluate trajectory, not just final answer: plan quality, tool choice, approvals, rollback correctness.
- Treat model/provider routing as an economic and UX variable.
- Require human approval for revenue-critical or trust-critical changes.

## Smart MCP defaults

- Link audit trail to rollout outcome, SLO impact, and business delta.
- Use policy tiers: `read-only -> plan-only -> simulate -> limited rollout -> approved execute`.
- Represent experiments, rollout phases, and outcome review as first-class objects.

## Deliverables

- Business hypothesis and KPI map.
- Rollout guardrail matrix.
- Outcome review template.
- Approval recommendation for high-impact changes.

## References

- `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md`
- DORA metrics guide and 2024 report
- 2025 DORA AI-assisted software development report
- Google Cloud Deploy canary guidance
- LaunchDarkly experimentation guidance
