---
name: techops-agent-ops
description: This skill should be used when working on TechOps, endpoint management, internal IT operations, server monitoring, troubleshooting, helpdesk automation, local or hybrid infrastructure support, or AI-agent-safe internal remediation workflows.
---

# TechOps agent ops

## Purpose

Operate internal IT and workplace systems safely with strong evidence, scoped administration, and human checkpoints for destructive actions.

Load `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md` for deeper context when detailed rationale or source expansion is needed.

## Use this skill when

- Design endpoint, identity, support, or internal server operations.
- Review troubleshooting or remediation workflows.
- Integrate MDM, EDR, CMDB, inventory, or ticketing tools.
- Decide which internal ops actions may be automated by AI agents.

## Operating model

1. Start with evidence collection and diagnosis.
2. Bind every action to scoped assets, identities, and tickets.
3. Use JIT elevation and minimal admin scope.
4. Gate destructive or wide-scope actions with multi-admin approval.
5. Preserve after-action summary and rollback path.

## SmartMCP integration

Use the `smartmcp` MCP server to request a scoped Tool Capsule for internal IT and workplace operations — diagnostics, troubleshooting, remediation, and support automation.

1. Call `tools/list` — SmartMCP returns only the `getMoreContext` tool with a `context_request_id`.
2. Call `getMoreContext(context_request_id, task_description)` — describe the internal ops task: affected assets, incident/ticket context, desired mode (diagnose, propose, remediate).
3. SmartMCP creates a session Tool Capsule: `observe`, `diagnose`, and `propose` tools are exposed; `remediate` and `destructive` tools are gated.
4. Work within the capsule. Wipe, script deploy, privilege change, and connector auth changes require multi-admin approval and ticket binding.
5. Every new `tools/list` resets the flow and requires fresh context.

SmartMCP defaults for this domain:
- `read-first, evidence-first, execute-last`.
- Capsule classes: `observe`, `diagnose`, `propose`, `remediate`, `destructive`.
- Multi-admin approval and ticket binding for destructive or wide-scope actions.
- After-action artifact saved after each remediation run.

When the `smartmcp` server is available, use `smartmcp__getMoreContext`. Otherwise describe the task in natural language.

## Best practices

- Manage full endpoint lifecycle from provisioning to retirement.
- Require phishing-resistant auth, compliant devices, and conditional access.
- Keep unified endpoint security posture across EDR, encryption, firewall, and patching.
- Build hybrid-work observability for device, server, identity, and user-visible health.
- Keep alerts high-signal and actionable.
- Make runbooks and troubleshooting guides machine-usable and human-usable.
- Use canary, rollback, and break-glass patterns for automation.
- Minimize employee data collection and access.

## AI-agent guardrails

- Use `read-first, evidence-first, execute-last`.
- Expose narrow connectors instead of a global admin token.
- Support pause, resume, and human handoff for long or risky flows.
- Prevent uncontrolled access to employee files, mail, chats, or sensitive endpoint data.

## Smart MCP defaults

- Create TechOps capsule classes: `observe`, `diagnose`, `propose`, `remediate`, `destructive`.
- Require multi-admin approval and ticket binding for wipe, script deploy, privilege change, and connector auth changes.
- Save an after-action artifact after each remediation run.

## Deliverables

- Troubleshooting flow.
- Ticket/asset/approval binding rules.
- Remediation approval matrix.
- After-action artifact template.

## References

- `docs/AI_Agent_DevOps_Best_Practices_Report_ru.md`
- Microsoft Intune endpoint security docs
- Windows Autopilot docs
- Google SRE guidance on alerting and troubleshooting
- CISA guidance on careful adoption of agentic AI services
