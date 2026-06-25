---
name: liveops-agent-ops
description: This skill should be used when working on LiveOps, remote config, feature flags, canary or blue-green rollout, A/B testing, zero-downtime release control, live model or provider routing, or AI-agent-safe production behavior changes.
---

# LiveOps agent ops

## Purpose

Operate a live service safely after release through config, flags, experiments, phased rollout, incident actions, and observable outcome control.

Load `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md` for deeper context when detailed rationale or source expansion is needed.

## Use this skill when

- Design feature-flag or remote-config changes.
- Plan zero-downtime rollout.
- Govern A/B tests or phased exposure.
- Change model/provider/tool policy in a live product.

## Operating model

1. Represent every live change as an object with owner, target audience, metrics, expiry, and kill switch.
2. Separate growth experiments from incident mitigation.
3. Use phased rollout with verification and fast rollback.
4. Preserve server-authoritative logic for sensitive live behavior.
5. Review live changes against reliability and business guardrails together.

## SmartMCP integration

Use the `smartmcp` MCP server to request a scoped Tool Capsule for live production operations — flags, config, rollouts, experiments, and incident actions.

1. Call `tools/list` — SmartMCP returns only the `getMoreContext` tool with a `context_request_id`.
2. Call `getMoreContext(context_request_id, task_description)` — describe the live change: what changes, target audience, rollout percentages, metrics, kill switch, and rollback plan.
3. SmartMCP creates a session Tool Capsule: observation and planning tools are exposed; live mutation and config-change tools are gated.
4. Work within the capsule. Model/provider route changes, tool-policy changes, and live config mutations require approval and staged rollout.
5. Every new `tools/list` resets the flow and requires fresh context.

SmartMCP defaults for this domain:
- `observe` and `propose` by default.
- Live mutations go through shadow -> internal -> canary -> wider phases.
- Every live change requires owner, expiry, kill switch, and outcome metrics.
- SmartMCP treats provider/model/tool-policy changes as production live changes.

When the `smartmcp` server is available, use `smartmcp__getMoreContext`. Otherwise describe the task in natural language.

## Best practices

- Use remote config and flags instead of redeploy for low-code live behavior changes.
- Keep production-critical rules on the server side.
- Instrument each live change on conversion, retention, latency, cost, and support impact.
- Use blue-green or phased canary for live code and data changes.
- Keep a kill switch for every meaningful live feature or route.
- Require cleanup and expiry for temporary live changes.
- Combine quantitative telemetry with qualitative user or support feedback.

## AI-agent guardrails

- Treat provider/model/tool-policy change as a live production change.
- Keep production context broader than mutation rights.
- Require explainable approval and rollback path for live mutations.

## Smart MCP defaults

- Treat Smart MCP as a LiveOps control plane for agent behavior.
- Roll out route or policy changes through shadow/internal/canary/wider phases.
- Attach owner, expiry, kill switch, and outcome metrics to each live change.

## Deliverables

- Live change plan.
- Rollout phase definition.
- Verification metrics and kill switch plan.
- Rollback and cleanup checklist.

## References

- `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md`
- LaunchDarkly experimentation docs
- Firebase Remote Config A/B testing docs
- Google Cloud Deploy canary docs
- Unity LiveOps and AWS game/live-ops guidance
