---
name: secops-agent-ops
description: This skill should be used when working on SecOps, detections, investigation, SOAR, incident response, runtime telemetry, identity security, AI-agent monitoring, or security auditability for Smart MCP.
---

# SecOps agent ops

## Purpose

Guide security operations for environments where AI agents observe, plan, propose, or occasionally execute operational actions.

Load `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md` for deeper context when detailed rationale or source expansion is needed.

## Use this skill when

- Design detections and incident workflows.
- Review SOAR or automation boundaries.
- Define agent-aware telemetry and audit events.
- Harden trust boundaries around MCP servers and tool adapters.

## Operating model

1. Centralize telemetry across identity, cloud, runtime, CI/CD, network, and agent layers.
2. Prioritize findings by business criticality, exposure, and exploitation status.
3. Use automation for enrichment and low-risk response.
4. Keep destructive or privilege-changing response behind approval.
5. Preserve evidence and traceability for every high-impact action.

## SmartMCP integration

Use the `smartmcp` MCP server to request a scoped Tool Capsule for security operations tasks — investigation, enrichment, triage, and controlled response.

1. Call `tools/list` — SmartMCP returns only the `getMoreContext` tool with a `context_request_id`.
2. Call `getMoreContext(context_request_id, task_description)` — describe the security task, affected scope, provider, and desired mode (read-only, investigate, respond).
3. SmartMCP creates a session Tool Capsule: observation and enrichment tools are exposed; destructive or privilege-changing tools are gated by policy.
4. Work within the capsule. Destructive response requires confirmation and approval; telemetry and audit events are emitted for every tool call.
5. Every new `tools/list` resets the flow and requires fresh context.

SmartMCP defaults for this domain:
- `read-only` for investigation by default.
- `enrichment + low-risk response` tools available with scope.
- Destructive or privilege-changing tools require approval and confirmation.
- Traces and logs emitted for intent, capsule, tool call, approval, and result.

When the `smartmcp` server is available, use `smartmcp__getMoreContext`. Otherwise describe the task in natural language.

## Best practices

- Treat identity security as a first-class SecOps domain.
- Use structured logs, traces, and normalized correlation IDs.
- Maintain runtime detection on cloud, host, container, and orchestration layers.
- Keep IR playbooks for secret leakage, credential theft, supply chain compromise, unauthorized cloud change, and exfiltration.
- Maintain kill switch and forced session termination controls.
- Separate trust domains for MCP servers and tool adapters.
- Connect detections to ownership and response policy.

## AI-agent guardrails

- Monitor `agent_id`, `model/provider`, `session_id`, `capsule_id`, `tool_name`, `approval_id`, and network destinations.
- Detect prompt injection, tool abuse, memory poisoning, approval manipulation, and denial-of-wallet patterns.
- Never let model confidence replace authorization.
- Require call-time policy re-evaluation before execution.

## Smart MCP defaults

- Emit traces and security logs for intent, capsule build, tool call, approval, and result.
- Detect hidden-tool bypass and anomalous tool frequency.
- Keep a per-server, per-provider trust model.
- Provide explainable “why blocked / why approved” evidence in analyst-facing UX.

## Deliverables

- Detection and response matrix.
- Agent-aware audit schema.
- SOAR boundary and approval design.
- Incident playbooks for agentic systems.

## References

- `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md`
- NIST CSF 2.0
- NIST AI RMF and Generative AI Profile
- CISA KEV catalog
- OpenTelemetry observability guidance
