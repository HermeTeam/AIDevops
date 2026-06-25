---
name: platops-agent-ops
description: This skill should be used when working on Platform Operations, internal developer platforms, self-service golden paths, service catalog, scorecards, platform product management, or AI-agent-safe platform capabilities.
---

# PlatOps agent ops

## Purpose

Design and operate an internal platform that is safe for both developers and AI agents, while reducing cognitive load and standardizing delivery.

Load `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md` for deeper context when detailed rationale or source expansion is needed.

## Use this skill when

- Define self-service capabilities or golden paths.
- Build or review service catalog and scorecards.
- Design platform adoption metrics and lifecycle controls.
- Decide how AI agents should consume internal platform capabilities.

## Operating model

1. Treat the platform as a product.
2. Deliver real self-service through UI/API/CLI, not through ticket theater.
3. Package golden paths with CI/CD, observability, security defaults, ownership, and rollback basics.
4. Keep a catalog as the operational source of truth.
5. Put policy and observability at the capability boundary.

## SmartMCP integration

Use the `smartmcp` MCP server to request a scoped Tool Capsule for platform operations tasks — designing golden paths, reviewing service catalogs, and managing self-service capabilities.

1. Call `tools/list` — SmartMCP returns only the `getMoreContext` tool with a `context_request_id`.
2. Call `getMoreContext(context_request_id, task_description)` — describe the platform capability, target teams, required tooling, and governance tier.
3. SmartMCP creates a session Tool Capsule: planning, catalog, and policy tools are selected; capability-escalation and platform-mutation tools are gated.
4. Work within the capsule. `Tool Capsule` is the platform contract; golden paths become machine-callable workflows with explicit approvals and rollback semantics.
5. Every new `tools/list` resets the flow and requires fresh context.

SmartMCP defaults for this domain:
- `plan-only` and `catalog-read` by default.
- Capsules serve as first-class platform capability contracts.
- Service catalog entries carry owner, runbook, SLO, allowed capsules, approval class, and data class.
- Platform scorecards track capsule coverage, trace completeness, and approval readiness.

When the `smartmcp` server is available, use `smartmcp__getMoreContext`. Otherwise describe the task in natural language.

## Best practices

- Maintain roadmap, adoption metrics, and feedback loops.
- Keep self-service paths fast and opinionated.
- Include ownership, docs, runbooks, SLO, and allowed capabilities in the catalog.
- Use scorecards for actionable engineering health.
- Embed security, observability, and cost controls into default platform paths.
- Version templates and policy packs with deprecation windows and migration playbooks.
- Optimize for pull-based adoption by making the platform faster and safer than manual work.

## AI-agent guardrails

- Make platform capabilities machine-callable with explicit side effects, approvals, and rollback semantics.
- Treat `Tool Capsule` as the capability contract.
- Avoid prompt-only safety; enforce controls at tool boundary.

## Smart MCP defaults

- Use capsules as first-class platform contracts.
- Extend the service catalog with owner, runbook, SLO, allowed capsules, approval class, and data class.
- Maintain platform scorecards for agent readiness: capsule coverage, trace completeness, approval coverage, rollback freshness.

## Deliverables

- Golden path definition.
- Capability contract and capsule class.
- Catalog/scorecard requirements.
- Platform adoption and safety KPI set.

## References

- `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md`
- CNCF Platforms White Paper
- Platform Engineering Maturity Model
- Backstage software catalog and templates docs
- Atlassian internal developer platform guidance
