# Technical Requirements Document (TRD)

# Smart MCP Cloud Control Plane

**Версия:** 0.1  
**Дата:** 27 мая 2026  
**Язык:** русский  
**Статус:** draft for technical architecture and engineering handoff  
**Основание:** `docs/Smart_MCP_Cloud_Control_Plane_BRD.md`, `docs/Smart_MCP_Cloud_Control_Plane_PRD.md`, `docs/Smart_MCP_UI_Best_Practices_Report_ru.md`, `docs/UI_Smart_MCP_LLM_Chats_UI_UX_Best_Practices_Report_ru.md`  
**Тип артефакта:** Full TRD / AI System TRD

---

## 1. Title and Change History

| Версия | Дата | Изменение | Основание |
|---|---|---|---|
| 0.1 | 27 мая 2026 | Первичная TRD-версия на основе BRD, PRD и UI best practices | BRD v1.0, PRD v0.1, UI reports |
| 0.1.1 | 01 июня 2026 | Зафиксирован session-aware MCP/LLM Tool Capsule flow в backend MVP | Реализованные endpoints и tests |

---

## 2. Technical Context / System Overview

Smart MCP Cloud Control Plane является техническим control plane между MCP-compatible AI clients, custom agents и облачной инфраструктурой. Система ограничивает доступ AI-агента к cloud, IaC, cost, security и governance tools через session-specific Tool Capsule, применяет policy/risk/billing checks до раскрытия инструментов и ведёт audit trail всех значимых действий.

MVP и первый commercial release имеют следующие технические границы:

- AWS-first cloud support;
- Terraform/OpenTofu-first IaC generation;
- read-only, plan-only и review-first execution model;
- no direct cloud apply и no unattended provisioning;
- dynamic MCP tool exposure на уровне сессии;
- billing-enabled SaaS foundation;
- dashboard/admin UI для governance, audit, billing, policies и Tool Capsule visibility.

Система не является replacement для Terraform Cloud, полноценной FinOps platform, CSPM, SIEM, AIOps или managed incident response platform. Для MVP она оркестрирует planning, review, PR, cost/security summaries и agent governance.

Backend framework - FastAPI, Python 3.14, 
DB - MongoDB + Atlas 
Frontend framework assistant-ui 

---

## 3. Purpose and Scope

### 3.1. Purpose

TRD переводит продуктовые требования Smart MCP Cloud Control Plane в технически проверяемые требования для архитектуры, API/contracts, data model, AI routing, security, billing, observability и UI surfaces.

### 3.2. Technical Scope

В TRD входят требования к следующим подсистемам:

- MCP Gateway;
- Auth / Identity / RBAC;
- Intent Classifier;
- Tool Registry;
- Smart Tool Router;
- Tool Capsule Manager;
- Policy Engine;
- Cloud Connectors, начиная с AWS;
- IaC Engine для Terraform/OpenTofu;
- Cost Engine;
- Security Review Engine;
- Approval Service;
- Audit Logger;
- Billing / Balance Service;
- Payment Provider Integration;
- Dashboard / Admin UI;
- Observability and analytics pipeline;
- AI/LLM evaluation, guardrails and fallback logic.

### 3.3. Downstream Consumers

Этот TRD предназначен для:

- backend engineering;
- frontend/dashboard engineering;
- platform/security engineering;
- AI/LLM runtime engineering;
- QA/test engineering;
- DevOps/SRE;
- product/design handoff refinement.

---

## 4. Technical In Scope / Out of Scope

### 4.1. Technical In Scope for MVP

| Area | Technical scope |
|---|---|
| MCP Gateway | MCP-compatible endpoint, `tools/list`, `tools/call`, dynamic session tool list, structured outputs |
| Tool Registry | tool catalog, metadata, risk labels, schemas, version/deprecation readiness, semantic index |
| Intent and Routing | intent extraction, provider/workload/budget extraction, hybrid tool selection, deterministic policy filtering |
| Tool Capsule | session-specific tool surface, hidden/selected tools, TTL, reproducibility metadata |
| AWS Connector | read-only discovery and plan-only input collection via least-privilege credentials |
| IaC | Terraform/OpenTofu generation for three MVP templates and plan-like validation |
| Cost | monthly estimate, assumptions, high-cost components, budget comparison, cost traps |
| Security | IAM breadth, public exposure, security group/network review, severity-based findings |
| Approval | governance/review approvals for risky flows, even without direct cloud apply |
| Audit | append-only preferred audit log for requests, routing, tool calls, policies, approvals, billing events |
| Billing | subscriptions, usage tracking, balance/credits, ledger, payment webhook idempotency, restricted mode |
| UI | Overview, Catalog, Entity Pages, assistant thread, prompt controls, structured tool cards, artifact review surfaces, Recommendations, Approvals, Audit, Billing, Policy Visibility and recovery UX |
| Conversation | user-agent dialog threads, message persistence with content parts, streaming SSE chat endpoint, thread history/resume, message lifecycle, retention and redaction rules |
| AI Eval | intent classification, tool selection, dangerous-tool non-exposure, output quality evaluation |

### 4.2. Technical Out of Scope for MVP and First Commercial Release

- direct `terraform apply` or direct cloud provisioning from product workflow;
- unattended mutating cloud actions;
- full Kubernetes/EKS day-2 operations;
- full compliance automation for SOC2/HIPAA/PCI;
- full Azure/GCP parity;
- enterprise-grade IAM hierarchy beyond core RBAC;
- full SIEM replacement;
- full FinOps platform replacement;
- deep enterprise billing systems integration beyond payment provider and ledger foundation;
- customer BYO model routing as default behavior, though future architecture must allow it.

---

## 5. Architecture Assumptions and Constraints

### 5.1. Logical Architecture Assumption

The TRD assumes the following logical component model:

```text
AI Client / Agent
    |
    | MCP or custom SDK
    v
Smart MCP Gateway
    |
    +-- Auth / Identity / RBAC
    +-- Intent Classifier
    +-- Policy Engine
    +-- Tool Registry
    +-- Smart Tool Router
    +-- Tool Capsule Manager
    +-- Audit Logger
    +-- Billing / Entitlement Guard
    |
    +-- Cloud Connectors
    |     +-- AWS Connector for MVP
    |     +-- Azure/GCP connector interfaces for future phases
    |
    +-- IaC Engine
    +-- Cost Engine
    +-- Security Engine
    +-- Approval Service
    +-- Payment Provider Integration
    +-- Dashboard / Admin UI
```

### 5.2. Technical Constraints

| Constraint ID | Constraint |
|---|---|
| TC-001 | MVP must be AWS-first but must not hard-code architecture in a way that prevents Azure/GCP connector addition. |
| TC-002 | First commercial release must remain plan/review/PR-first and must not expose direct cloud apply. |
| TC-003 | Terraform/OpenTofu are the only primary IaC engines in MVP and first commercial release. |
| TC-004 | Policy filtering must happen before any tool is exposed to an AI client. |
| TC-005 | Model output must never override deterministic policy, billing, RBAC or risk gates. |
| TC-006 | Long-lived cloud secrets must not be stored in plaintext. |
| TC-007 | All billable events must be entitlement-checked before execution and ledger-recorded according to billing policy. |
| TC-008 | Audit logging must be part of critical action execution; mutating/future irreversible actions must not proceed if audit write fails. |
| TC-009 | UI must expose policy reasons, hidden tools, blocked actions and current mode rather than hiding governance logic. |

### 5.3. Assumptions

| Assumption ID | Assumption | Status |
|---|---|---|
| A-001 | MCP client adoption continues across Claude Code, Cursor, VS Code-like and custom agent workflows. | Needs validation |
| A-002 | Qwen-class models are acceptable default intent/routing models in early stages. | Needs quality/cost validation |
| A-003 | Users accept no-apply plan/review-first workflows for MVP and first commercial release. | Needs beta validation |
| A-004 | Open-source core improves developer trust and adoption. | Packaging unresolved |
| A-005 | AWS IAM role/OIDC is viable for initial least-privilege AWS integration. | Needs connector design |

---

## 6. Functional Technical Requirements

### 6.1. MCP Gateway

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-001 | Gateway must expose an MCP-compatible endpoint for supported AI clients and custom agents. | Must | MCP client integration test |
| TR-FR-002 | Gateway must support `tools/list` using either the active Tool Capsule or the session-aware `getMoreContext` discovery flow, but must never expose the full registry directly. | Must | Contract test |
| TR-FR-003 | Gateway must support `tools/call` proxying through auth, billing, policy and audit gates. | Must | Integration test |
| TR-FR-004 | Gateway must return structured tool outputs with machine-readable status, summary and evidence fields. | Must | Schema validation |
| TR-FR-005 | Gateway should notify or instruct clients about tool list changes where client/protocol mode supports it. | Should | Client compatibility test |
| TR-FR-006 | Gateway must provide deterministic error responses for blocked, hidden, expired, unauthorized and low-balance tool calls. | Must | Negative contract tests |

### 6.2. Auth, Identity and RBAC

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-010 | System must identify organization, workspace, user, agent and client integration for each request. | Must | Auth integration test |
| TR-FR-011 | System must enforce RBAC for tool exposure, policy management, audit access, billing access and approval actions. | Must | Authorization test matrix |
| TR-FR-012 | New workspaces must default to read-only mode. | Must | Workspace creation test |
| TR-FR-013 | System must support future SSO/SAML/OIDC without requiring redesign of identity entities. | Should | Architecture review |

### 6.3. Tool Registry

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-020 | Registry must store each tool with name, description, input schema, output schema and version. | Must | Schema migration / validation |
| TR-FR-021 | Registry must store provider, category, stage, risk level, required permissions, cost impact, mutability and tags. | Must | Registry data validation |
| TR-FR-022 | Registry must support disabling and deprecating tools without deleting audit history. | Should | Lifecycle test |
| TR-FR-023 | Registry must maintain or reference a semantic index for tool discovery. | Must | Index build test |
| TR-FR-024 | Tool descriptions exposed to agents must be context-efficient and must not contain secrets or hidden policy internals. | Must | Content review / automated lint |

### 6.4. Intent Classifier

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-030 | Classifier must categorize requests into supported intents: architecture planning, IaC generation, cost estimate, security review, cloud inventory, migration planning, troubleshooting and deployment plan. | Must | Evaluation suite |
| TR-FR-031 | Classifier must extract cloud provider, workload type, risk mode, budget constraints and compliance constraints when present. | Must | Evaluation suite |
| TR-FR-032 | Classifier must return confidence score and ambiguity indicators. | Should | Schema validation |
| TR-FR-033 | Low confidence or ambiguous requests must trigger clarification or safer reduced-scope routing. | Must | Fallback scenario tests |
| TR-FR-034 | Model selection must use a system-configured allowed model list with Qwen as the default for MVP. | Must | Config test |

### 6.5. Smart Tool Router

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-040 | Router must select top-K relevant tools using hybrid search: semantic search, keyword/BM25 and rule-based filters. | Must | Routing evaluation |
| TR-FR-041 | Router must apply RBAC, policy and risk filters before exposing any tool to the agent. | Must | Security test |
| TR-FR-042 | Dangerous tools must be hidden by default. | Must | Safety regression test |
| TR-FR-043 | Router must enforce max visible tools per session. | Must | Capsule contract test |
| TR-FR-044 | Router should calculate Tool Diet Score based on hidden irrelevant tools and context reduction. | Should | Analytics test |
| TR-FR-045 | Router uncertainty must reduce capability exposure rather than expand it. | Must | Fallback test |

### 6.6. Tool Capsule Manager

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-050 | System must create a session-specific Tool Capsule for each routed workflow. | Must | Integration test |
| TR-FR-051 | Capsule must include selected tools, hidden tools, policy mode, risk boundaries, session metadata, TTL and reproducibility fields. | Must | Schema validation |
| TR-FR-052 | Capsule expiry must prevent further tool calls unless renewed or recreated. | Must | Expiry test |
| TR-FR-053 | Capsule state must be visible in dashboard/admin UI with policy explanations. | Must | UI acceptance test |
| TR-FR-054 | Capsule must be replayable for audit review without re-exposing hidden tools to the original agent. | Should | Audit replay test |
| TR-FR-055 | System must re-evaluate the active Tool Capsule on every new user turn, workflow transition, policy state change, billing state change and TTL expiration. | Must | Capsule lifecycle test |
| TR-FR-056 | System must compare the newly inferred request context with the active capsule context fingerprint before deciding whether to reuse, patch or rebuild the capsule. | Must | Fingerprint comparison test |
| TR-FR-057 | Capsule rebuild must be mandatory when intent, provider, workspace, cloud account, environment, policy mode, risk level, compliance constraint or workflow stage changes materially. | Must | Rebuild trigger scenario tests |
| TR-FR-058 | Capsule patch may be used only when the intent and governance boundary remain unchanged and the user modifies parameters within the same task context. | Should | Patch scenario tests |
| TR-FR-059 | Capsule updates must create a new capsule version or linked replacement with update reason recorded for audit. | Must | Audit/versioning test |

### 6.6.1. MVP implementation note as of 01 June 2026

Backend MVP currently supports both gateway modes in parallel:

- legacy capsule-based endpoints:
  - `GET /mcp/tools/list/{capsule_id}`
  - `POST /mcp/tools/call/{capsule_id}`
- new session-aware endpoints:
  - `GET /mcp/sessions/{session_id}/tools/list`
  - `POST /mcp/sessions/{session_id}/tools/call`

Session-aware flow behavior in current implementation:

1. first `tools/list` returns only synthetic tool `getMoreContext` plus `context_request_id`;
2. `getMoreContext` triggers LLM classification and deterministic policy filtering;
3. a new Tool Capsule is created with `source = llm_assisted`;
4. concrete tools are available only through `GET /mcp/sessions/{session_id}/tools/list?context_request_id=...`;
5. every new `tools/list` without query resets the session back to `awaiting_context`.

### 6.7. AWS Connector

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-060 | MVP connector must support AWS account connection through least-privilege IAM role/OIDC flow. | Must | AWS sandbox integration test |
| TR-FR-061 | Connector must support read-only resource discovery needed for MVP templates and reviews. | Must | Connector test suite |
| TR-FR-062 | Connector must not store long-lived AWS secrets in plaintext. | Must | Security review |
| TR-FR-063 | Connector outputs must be summarized or redacted before storage when raw data contains sensitive metadata. | Must | Data handling test |
| TR-FR-064 | Connector abstraction must allow future Azure/GCP connectors to expose provider-normalized discovery and planning primitives. | Should | Architecture review |

### 6.8. IaC Engine

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-070 | Engine must generate Terraform/OpenTofu artifacts for SaaS web app, AI backend and media upload app templates. | Must | Golden artifact tests |
| TR-FR-071 | Engine must produce architecture decision records for generated infrastructure plans. | Must | Output schema test |
| TR-FR-072 | Engine must perform `terraform validate` or equivalent safe validation where feasible. | Must | Validation test |
| TR-FR-073 | Engine must not execute `apply` in MVP or first commercial release. | Must | Safety test / command allowlist |
| TR-FR-074 | Engine should generate diagram spec for architecture visualization. | Should | Artifact contract test |

### 6.9. Cost Engine

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-080 | Engine must produce monthly cost estimates for proposed architectures. | Must | Cost output contract test |
| TR-FR-081 | Estimates must include assumptions, currency, confidence/range where known, and high-cost components. | Must | Schema validation |
| TR-FR-082 | Engine must compare estimated cost against user-provided budget constraints. | Must | Scenario test |
| TR-FR-083 | Engine should warn about NAT Gateway, data transfer, overprovisioned DB, idle resources and similar traps. | Should | Rule test |
| TR-FR-084 | Cost estimates must be labelled as estimates, not cloud provider invoices or guaranteed prices. | Must | Content validation |

### 6.10. Security Review Engine

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-090 | Engine must classify findings by severity. | Must | Schema validation |
| TR-FR-091 | Engine must check IAM breadth, public S3 exposure, public load balancers, security groups and sensitive secret paths where data is available. | Must | Security scenario tests |
| TR-FR-092 | Engine must produce evidence, affected entity and recommended action for each finding. | Must | Output contract test |
| TR-FR-093 | Engine should support policy-as-code rule evaluation. | Should | Policy engine integration test |
| TR-FR-094 | Formal SOC2/HIPAA/PCI compliance automation must be marked as future scope unless separately specified. | Must | Scope review |

### 6.11. Approval Service

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-100 | Approval requests must include requester, agent, workspace, tool/capsule, plan/diff, cost impact, security findings, policy reason and approver status. | Must | Schema validation |
| TR-FR-101 | Dangerous or risky operations must be blocked by default unless policy explicitly permits an approval path. | Must | Policy test |
| TR-FR-102 | In the no-apply release model, approval must function as review/governance state and PR/workflow gate, not as direct cloud execution permission. | Must | Workflow test |
| TR-FR-103 | Approval service failure must keep dangerous actions blocked. | Must | Resilience test |

### 6.12. Audit Logger

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-110 | System must log each request, selected tools, tool calls, policy decisions, approval states and billable event references. | Must | Audit integration test |
| TR-FR-111 | Audit events must include user identity, agent identity, org, workspace, cloud account, capsule and output summary where applicable. | Must | Schema validation |
| TR-FR-112 | Audit log must not store plaintext credentials. | Must | Security test |
| TR-FR-113 | Audit storage should be append-only or immutable for critical events. | Should | Architecture review |
| TR-FR-114 | Enterprise version should support SIEM/log sink export. | Could | Future integration test |

### 6.13. Billing / Balance Service

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-120 | System must track subscriptions, usage, balance and billable events. | Must | Billing integration test |
| TR-FR-121 | System must maintain ledger-first accounting for credits, charges, refunds, chargebacks, adjustments, bonus credits and expiration. | Must | Ledger invariants test |
| TR-FR-122 | Payment webhooks must be idempotently processed. | Must | Webhook replay test |
| TR-FR-123 | Paid actions must be blocked or restricted when balance or entitlement is insufficient according to billing policy. | Must | Restricted mode test |
| TR-FR-124 | Dashboard must expose current plan, balance, usage, forecast, payment status and low-balance alerts. | Must | UI acceptance test |
| TR-FR-125 | Auto top-up, spending limits, tax/VAT metadata and invoice exports should be supported after core billing is stable. | Should | Future billing tests |

### 6.14. Dashboard / Admin UI

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-130 | UI must provide MVP surfaces: Overview, Catalog, Entity Pages, Recommendations, Approvals, Audit/Activity, Billing & Usage and Policy Visibility. | Must | UI route acceptance test |
| TR-FR-131 | UI must expose global scope filters: org, workspace, cloud account, environment, service, agent and time range where applicable. | Must | UI acceptance test |
| TR-FR-132 | UI must show policy reasons for hidden tools, blocked actions, approval requirements and restricted mode. | Must | UX acceptance test |
| TR-FR-133 | UI must support search across agents, services, cloud accounts, environments, tool capsules, policies, findings, budgets, approvals, audit events, repos, runbooks and owners where data exists. | Should | Search test |
| TR-FR-134 | UI must support drilldown pattern from summary to entity, evidence and action. | Must | UX acceptance test |
| TR-FR-135 | Role-aware dashboards must share a common entity model and must not create separate siloed data models. | Must | Design/architecture review |
| TR-FR-136 | UI must implement a conversation-first but not chat-only workflow: assistant thread launches the flow, while artifacts, findings, approvals and evidence open in structured surfaces rather than long freeform chat blobs. | Must | UX acceptance test |
| TR-FR-137 | The primary assistant surface must provide first-run guidance through broad prompt starters, explicit capability/limitation copy and visible mode badges for AWS-first, plan-only and no-direct-apply constraints. | Must | UI acceptance test |
| TR-FR-138 | Prompt input must support prompt controls appropriate for MVP scope, including examples, attachments readiness, scope/output hints and deterministic disabled/loading states. | Must | Interaction test |
| TR-FR-139 | Tool calls, approval requests, artifact generation and similar high-value events must render as structured cards/widgets with explicit states such as loading, partial, success, blocked, expired and error. | Must | Component contract test |
| TR-FR-140 | UI must keep text summary separate from detailed evidence using progressive disclosure, with tabs, drawers, panels or expanders for Terraform, validation, findings, policy traces and audit payloads. | Must | UX acceptance test |
| TR-FR-141 | When streaming responses are introduced, the UI must preserve reading position, avoid forced autoscroll-to-bottom and prefer section-by-section streaming with a jump-to-latest affordance where needed. | Should | Frontend interaction test |
| TR-FR-142 | UI must provide recovery actions for key failure states, including retry, edit-and-resend, rebuild capsule, open billing for entitlement issues and open policy explanation for denied actions. | Must | Failure scenario test |
| TR-FR-143 | Thread, capsule, artifact, approval and audit identifiers must remain linked in the UI model so users can replay context and navigate between conversation, evidence and governance surfaces. | Must | End-to-end navigation test |

### 6.15. Conversation Persistence

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-150 | System must persist user-agent conversation threads scoped to organization, workspace, user and agent. | Must | Repository integration test |
| TR-FR-151 | Each conversation message must preserve role, content parts, status, timestamps and links to capsule/artifact/audit where applicable. | Must | Schema validation |
| TR-FR-152 | System must support listing user-accessible threads by workspace, status and agent with pagination. | Must | API contract test |
| TR-FR-153 | System must support retrieving a full thread with ordered messages and linked entities. | Must | Integration test |
| TR-FR-154 | System must support appending user, assistant, tool and system messages with sequence numbering. | Must | Repository test |
| TR-FR-155 | Thread and message state must survive backend restarts once persistence adapter is enabled. | Must | Persistence regression test |
| TR-FR-156 | System must support soft-archive and soft-delete of threads without losing audit data. | Must | Lifecycle test |
| TR-FR-157 | Conversation data must follow retention rules by plan tier. | Must | Retention job test |
| TR-FR-158 | Sensitive data in messages must be redacted or classified before durable storage. | Must | Redaction test |
| TR-FR-159 | UI must be able to resume a previous planning run from stored thread state. | Should | End-to-end UX test |
| TR-FR-160 | Thread title must be auto-generable from the first user prompt. | Should | UI acceptance test |
| TR-FR-161 | Message content parts must support types: text, tool_call, tool_result, artifact_ref, capsule_ref, approval_ref, audit_ref, error and system_status. | Must | Content part validation |

### 6.16. Streaming Chat Endpoint

| ID | Requirement | Priority | Verification |
|---|---|---|---|
| TR-FR-170 | System must provide a streaming SSE endpoint for chat workflows. | Must | SSE contract test |
| TR-FR-171 | Streaming endpoint must accept a prompt and optional thread/session identifiers and return SSE events. | Must | API contract test |
| TR-FR-172 | Stream events must include text_delta, tool_call_start, tool_result, capsule_ref, artifact_ref, approval_ref, error and done events. | Must | Event contract test |
| TR-FR-173 | Each stream event must carry message_id, thread_id and sequence number for client-side ordering. | Must | Schema validation |
| TR-FR-174 | Streaming must emit events sequentially for intent classification, tool routing, capsule creation, artifact generation and per-tool results. | Must | Ordering test |
| TR-FR-175 | Streaming must finalize the assistant message on completion and store all content parts for future replay. | Must | Persistence test |
| TR-FR-176 | On error during streaming, the UI must preserve the user prompt, thread context and any partial results up to the failure point. | Must | Error resilience test |
| TR-FR-177 | Streaming endpoint must apply the same policy, billing, RBAC and audit gates as synchronous endpoints. | Must | Gate integration test |
| TR-FR-178 | Existing synchronous `/api/control-plane/plan` must remain functional and must store thread/messages when `thread_id` is provided. | Must | Backward compatibility test |
| TR-FR-179 | SSE transport must handle proxy/CDN buffering by sending periodic keep-alive comments where needed. | Should | Network compatibility test |
| TR-FR-180 | Streaming endpoint must support cancellation: client disconnect must trigger cleanup of partial state. | Should | Cancellation test |

---

## 7. Non-Functional Requirements

### 7.1. Security

| ID | Requirement | Target / Constraint | Verification |
|---|---|---|---|
| TR-NFR-001 | Data in transit must be encrypted. | TLS 1.2+, TLS 1.3 preferred | Security scan |
| TR-NFR-002 | Data at rest must be encrypted. | AES-256 or cloud-native equivalent | Infrastructure review |
| TR-NFR-003 | Cloud secrets and tokens must use KMS/Vault-backed storage or equivalent. | No plaintext secrets | Security review |
| TR-NFR-004 | Access must follow least privilege and RBAC. | Deny by default for unknown access | Authorization tests |
| TR-NFR-005 | Tenant data must be logically isolated in SaaS. | Strong logical isolation | Security architecture review |
| TR-NFR-006 | Model prompts, tool outputs and logs must apply redaction rules for secrets and credentials. | No credentials in audit/logs | Redaction tests |

### 7.2. Performance

| ID | Requirement | Target | Verification |
|---|---|---:|---|
| TR-NFR-010 | Intent classification latency | < 2 sec p95 | Load test |
| TR-NFR-011 | Tool routing latency after registry warm-up | < 1 sec p95 | Load test |
| TR-NFR-012 | Tool Capsule creation latency | < 2 sec p95 | Load test |
| TR-NFR-013 | Architecture + IaC + cost/security summary generation for MVP templates | < 3 min | Scenario test |
| TR-NFR-014 | Dashboard page load | < 2 sec p95 | Frontend performance test |
| TR-NFR-015 | API availability | 99.5% MVP, 99.9% commercial target | SLO monitoring |

### 7.3. Reliability and Fail-Safe Behavior

| ID | Failure | Required behavior |
|---|---|---|
| TR-NFR-020 | Policy engine unavailable | Deny by default |
| TR-NFR-021 | Audit write unavailable | Block mutating/future irreversible actions; log recovery event when restored |
| TR-NFR-022 | Approval service unavailable | Keep dangerous actions blocked |
| TR-NFR-023 | Tool router uncertain | Ask clarification or reduce to read-only/plan-only |
| TR-NFR-024 | Billing service unavailable | Block paid operations except safe/free/read-only and billing recovery actions |
| TR-NFR-025 | Cloud API unavailable | Degrade gracefully and return partial/evidence-labelled results |
| TR-NFR-026 | Model provider unavailable | Use configured fallback or safe clarification/reduced-scope behavior |

### 7.4. Scalability

System must scale by:

- organizations and workspaces;
- connected cloud accounts;
- registry tools and semantic index size;
- concurrent MCP sessions;
- Tool Capsules;
- audit event volume;
- IaC plans and security scans;
- billable events and ledger transactions;
- dashboard search and filtering dimensions.

Exact capacity targets are not specified in source documents and must be defined before commercial launch load testing.

### 7.5. Maintainability

| ID | Requirement |
|---|---|
| TR-NFR-030 | Tool definitions, risk classifications and policy rules must be versioned or migration-safe. |
| TR-NFR-031 | Connector interfaces must isolate provider-specific logic from routing and UI surfaces. |
| TR-NFR-032 | Billing ledger operations must be testable as deterministic state transitions. |
| TR-NFR-033 | Evaluation datasets must be versioned to detect regression in AI behavior. |

### 7.6. UX accessibility and responsiveness

| ID | Requirement | Target / Constraint | Verification |
|---|---|---|---|
| TR-NFR-040 | The assistant thread and surrounding controls must support keyboard-first operation. | Send, retry, open details, tab navigation and drawer interaction accessible without mouse | Keyboard accessibility test |
| TR-NFR-041 | Icon-only controls must have text labels, tooltips or accessible names; status meaning must not rely on color alone. | WCAG AA-aligned labeling and contrast | Accessibility review |
| TR-NFR-042 | UI must preserve readable layouts across desktop, tablet and mobile by keeping dense evidence surfaces outside narrow chat bubbles. | Desktop side panel or side-by-side, tablet collapsible drawer, mobile sheet/drawer pattern | Responsive layout test |
| TR-NFR-043 | Rich chat surfaces that display long code, findings or policy evidence should support resize, maximize or equivalent expansion behavior where screen size permits. | Rich content not trapped in cramped popover-sized viewport | Frontend usability test |

### 7.7. Streaming performance

| ID | Requirement | Target | Verification |
|---|---|---|---|
| TR-NFR-050 | First text_delta event latency after prompt submission | < 800 ms p95 | Load test |
| TR-NFR-051 | Time from first text_delta to done event for MVP templates | < 3 min | Scenario test |
| TR-NFR-052 | SSE event throughput | 10+ events/sec during active generation | Throughput test |
| TR-NFR-053 | Connection stability | 99% of streams complete without transport error for run under 5 min | Reliability test |

### 7.8. Conversation storage scalability

| ID | Requirement | Target | Verification |
|---|---|---|---|
| TR-NFR-060 | Thread list query latency | < 500 ms p95 for workspace with up to 1000 threads | Query test |
| TR-NFR-061 | Message append write latency | < 100 ms p95 | Write test |
| TR-NFR-062 | Full thread load with 200 messages | < 1 sec p95 | Load test |
| TR-NFR-063 | Maximum messages per thread | configurable, default 200 | Config test |

---

## 8. External Interface Requirements

### 8.1. MCP Client Interface

| Field | Requirement |
|---|---|
| Consumers | Claude Code-like clients, Cursor-like IDE clients, VS Code/Copilot-compatible workflows, custom agents |
| Protocol | MCP-compatible transport and lifecycle; exact MCP version requires confirmation |
| Required operations | `tools/list`, `tools/call` |
| Dynamic behavior | `tools/list` returns active Tool Capsule tools, not full registry |
| Output | Structured result with `status`, `summary`, `data`, `evidence`, `warnings`, `policyDecision`, `auditEventId` where applicable |
| Error semantics | Unauthorized, hidden tool, expired capsule, policy denied, approval required, insufficient balance, dependency unavailable |
| Versioning | Gateway should expose server/protocol capability metadata where supported |

### 8.2. Custom SDK / API Interface

| Field | Requirement |
|---|---|
| Purpose | Allow non-MCP custom agents and platform teams to request classification, routing, capsules, artifacts and audit traces |
| Auth | Workspace-scoped token or identity mechanism, subject to RBAC |
| Required behaviors | Request intent classification, create capsule, call permitted tools, retrieve artifacts, inspect audit status |
| Constraints | Must apply the same policy, billing and audit gates as MCP calls |
| Documentation | Text integration guideline and reference flow required for MVP |

### 8.3. AWS Interface

| Field | Requirement |
|---|---|
| Purpose | Read-only discovery and plan-only input collection |
| Auth | IAM role/OIDC preferred for MVP |
| Permissions | Least-privilege read-only permissions for supported discovery scope |
| Outputs | Normalized cloud resource metadata, cost-relevant metadata, security-relevant metadata |
| Constraints | No direct mutating cloud action in MVP or first commercial release |
| Failure behavior | Partial results must indicate missing permissions or API failures |

### 8.4. GitHub Interface

| Field | Requirement |
|---|---|
| Purpose | PR-oriented IaC/security/cost review and output publishing |
| MVP behavior | Generate PR output as comment, check-run, summary artifact or PR body update; exact mode is open |
| Required data | Repository, branch/PR context, generated artifact references, review summary, findings |
| Security | GitHub permissions must be minimal and scoped to repositories/workspaces |
| Open issue | Exact GitHub App vs token model requires design decision |

### 8.6. Streaming Chat Interface

| Field | Requirement |
|---|---|
| Purpose | Provide SSE-based streaming chat endpoint for assistant-driven workflows |
| Protocol | Server-Sent Events (SSE) via text/event-stream |
| Endpoint | `POST /api/chat/stream` |
| Request | JSON with `prompt`, optional `thread_id` and `session_id` |
| Events | text_delta, tool_call_start, tool_call_delta, tool_result, capsule_ref, artifact_ref, approval_ref, error, done |
| Message preservation | All content parts stored on completion; failed messages preserve partial parts |
| Error semantics | Same deterministic codes as sync endpoints; stream error events include reasonCode |
| Cancellation | Client disconnect must trigger cleanup of partial assistant message state |
| Keep-alive | Periodic comment lines when generation is slow, to prevent proxy timeout |
| Versioning | Event schema version exposed in done event metadata |

---

### 8.5. Payment Provider Interface

| Field | Requirement |
|---|---|
| Primary provider | Stripe first for MVP unless geography requires alternative |
| Future providers | Paddle, CloudPayments, YooKassa depending on target markets |
| Required operations | Subscription activation, top-up, webhook processing, refunds/chargebacks where supported |
| Webhooks | Must be idempotent and ledger-backed |
| Data | Store provider event ID, event type, amount, currency, org/workspace mapping, processing status |
| Open issue | Responsibility split for invoices/receipts/tax handling requires billing policy decision |

---

## 9. Data Models / Contracts / Validation Rules

This section defines implementation-facing logical contracts. Exact database schema and API schema remain downstream design artifacts.

### 9.1. Core Entity Register

| Entity | Required purpose |
|---|---|
| Organization | Tenant/customer boundary and billing owner by default |
| Workspace | Project/workflow boundary under organization |
| User | Human identity and RBAC subject |
| Agent | AI client identity and audit subject |
| Cloud Account | Connected AWS/Azure/GCP account/subscription/project |
| Tool | MCP-callable capability with schema and metadata |
| Capability | Higher-level permission grouping used by policies |
| Tool Capsule | Session-specific exposed/hidden tool set |
| Policy | Access, risk, approval and billing control rules |
| Policy Decision | Result of policy evaluation |
| Audit Event | Append-only record of important system action |
| Approval Request | HITL review or governance gate state |
| IaC Artifact | Generated Terraform/OpenTofu or future IaC artifact |
| Cost Estimate | Estimated cloud cost output and assumptions |
| Security Finding | Security review issue with severity/evidence/action |
| Recommendation | Action-oriented finding across cost/security/IaC/policy |
| Subscription | Product plan and entitlement model |
| Balance Account | Monetary or credit balance for org/workspace |
| Ledger Transaction | Immutable financial movement |
| Payment Event | Payment provider webhook or payment state change |
| Invoice / Receipt | Billing document reference and metadata |
| Spending Limit | Budget guardrail for org/workspace/agent/time period |
| Conversation Thread | User-agent dialog container scoped to workspace/user/agent |
| Conversation Message | Individual message with role, content parts, status and entity links |
| Message Content Part | Typed content block (text, tool_call, artifact_ref, capsule_ref, etc.) |
| Stream Event | SSE event emitted during streaming chat workflow |

### 9.2. Tool Contract

Required fields:

- `id`;
- `name`;
- `description`;
- `inputSchema`;
- `outputSchema`;
- `provider`;
- `category`;
- `stage`;
- `riskLevel` using L0-L5 taxonomy;
- `requiredPermissions`;
- `costImpact`;
- `mutability`;
- `supportedModes`;
- `tags`;
- `version`;
- `status` such as active, disabled, deprecated;
- `createdAt`, `updatedAt`.

Validation rules:

- tool name must be unique within registry namespace and version;
- active tools must have input/output schemas;
- L3-L5 tools must define required approval or blocked behavior;
- tools with secret or credential exposure risk must be hidden by default;
- deprecated tools must remain resolvable for historical audit references.

### 9.3. Intent Classification Result Contract

Required fields:

- `intent`;
- `confidence`;
- `cloudProvider`;
- `workloadType`;
- `riskMode`;
- `budgetConstraints`;
- `complianceConstraints`;
- `ambiguityFlags`;
- `clarificationQuestions`;
- `modelUsed`;
- `modelProvider`;
- `tokenUsage` where available.

Validation rules:

- low confidence must set ambiguity or clarification output;
- absent provider must not default to mutating behavior;
- budget and compliance constraints must preserve source text references where possible.

### 9.4. Tool Capsule Contract

Required fields:

- `id`;
- `organizationId`;
- `workspaceId`;
- `userId` or `agentId`;
- `sessionId`;
- `intentResultId`;
- `contextFingerprint`;
- `capsuleVersion`;
- `parentCapsuleId` where applicable;
- `updateReason` where applicable;
- `selectedToolIds`;
- `hiddenToolIds` or hidden tool summaries;
- `policyMode`;
- `riskBoundaries`;
- `maxVisibleTools`;
- `contextBudget` where used;
- `toolDietScore` where available;
- `expiresAt`;
- `createdAt`;
- `auditEventIds`.

Validation rules:

- selected tools must be allowed by RBAC and policy;
- selected tools must not include blocked dangerous tools by default;
- expired capsules must not authorize tool calls;
- dashboard visibility must show selected tools, hidden tools summary and policy reasons;
- context fingerprint must include enough normalized context to detect material changes in intent, provider, workspace, cloud account, environment, workload type, policy mode, risk level, budget constraints, compliance constraints and workflow stage;
- capsule lifecycle decision must be one of `reuse`, `patch`, `rebuild` or `clarify_before_rebuild`;
- rebuild must create a new capsule version or linked replacement rather than mutating historical audit state;
- update reason must use stable reason codes such as `intent_changed`, `scope_changed`, `workflow_stage_changed`, `risk_escalation`, `policy_changed`, `billing_state_changed`, `ttl_expired`, `manual_rebuild` or `clarification_required`.

### 9.4.1. Tool Capsule Lifecycle Decision Rules

| Decision | Required condition | Required behavior |
|---|---|---|
| `reuse` | New request stays within the same intent, scope, workflow stage, policy mode, risk boundary and billing state | Continue using active capsule and record reuse decision where audit-relevant |
| `patch` | Intent and governance boundary are unchanged, but user changes parameters inside the same task context | Re-score affected tools if needed, update capsule version and preserve parent capsule link |
| `rebuild` | Material change in intent, provider, workspace, cloud account, environment, workflow stage, policy mode, risk level, compliance constraint, policy state, billing state or TTL | Run routing and policy filtering again, issue new capsule version or linked replacement, notify/surface tool-list change where supported |
| `clarify_before_rebuild` | Context change is likely but ambiguous or could expand risk/scope unsafely | Ask clarification and keep current capsule unchanged or reduce to safer read-only scope |

Mandatory rebuild triggers:

- intent changes, for example `cloud_inventory` to `iac_generation`;
- cloud provider changes, for example AWS to GCP;
- workspace, cloud account, environment, service or region scope changes materially;
- workflow stage changes, for example discovery to planning, planning to security review, or review to approval packaging;
- policy mode changes, for example read-only to plan-only;
- requested risk level increases or a dangerous operation appears;
- compliance constraints are added or changed;
- billing state changes to insufficient balance or restricted mode;
- active policy or RBAC state changes;
- capsule TTL expires.

### 9.5. Policy Decision Contract

Required fields:

- `decision`: allow, deny, require_approval, restrict, ask_clarification;
- `policyIds`;
- `riskLevel`;
- `reasonCode`;
- `humanReadableReason`;
- `evidence`;
- `requiredApproverRole` where applicable;
- `createdAt`.

Validation rules:

- policy failure must produce deny decision;
- billing insufficiency must produce restrict or deny according to billing policy;
- model-generated recommendations must not bypass policy decisions.

### 9.6. Audit Event Contract

Required fields:

- `id`;
- `organizationId`;
- `workspaceId`;
- `userId`;
- `agentId`;
- `clientType`;
- `cloudAccountId` where applicable;
- `sessionId`;
- `toolCapsuleId`;
- `eventType`;
- `inputSummary`;
- `outputSummary`;
- `toolCallId` where applicable;
- `policyDecisionId`;
- `approvalRequestId`;
- `billingEventId`;
- `timestamp`.

Validation rules:

- plaintext credentials must not be stored;
- raw cloud outputs must be minimized, redacted or retention-controlled;
- critical events should be append-only or immutable;
- audit export must preserve identity, time and decision context.

### 9.7. Cost Estimate Contract

Required fields:

- `id`;
- `architectureOrArtifactId`;
- `currency`;
- `monthlyEstimate`;
- `estimateRange` where known;
- `assumptions`;
- `lineItems`;
- `highCostComponents`;
- `costTraps`;
- `budgetComparison`;
- `generatedAt`.

Validation rules:

- estimates must distinguish proposed cloud infrastructure cost from Smart MCP product billing;
- estimates must include assumptions;
- over-budget results must generate warning and may trigger approval/review state.

### 9.8. Security Finding Contract

Required fields:

- `id`;
- `severity`;
- `category`;
- `affectedEntity`;
- `evidence`;
- `policyRuleId` where applicable;
- `recommendation`;
- `owner` where known;
- `status`;
- `createdAt`.

Validation rules:

- critical findings must be visible in review output;
- findings must include evidence, not only severity;
- public exposure and broad IAM findings must be policy-addressable.

### 9.9. Ledger Transaction Contract

Required fields:

- `id`;
- `organizationId`;
- `workspaceId` where applicable;
- `balanceAccountId`;
- `type`: charge, credit, refund, adjustment, bonus_credit, expiration;
- `amount`;
- `currency` or `creditUnit`;
- `sourceEventId`;
- `idempotencyKey`;
- `createdAt`;
- `createdBy`.

Validation rules:

- ledger records must be immutable after creation;
- payment webhooks must not create duplicate ledger records for same idempotency key;
- refunds and chargebacks must create compensating transactions rather than mutating original records.

### 9.10. Conversation Thread Contract

Required fields:

- `id`;
- `organizationId`;
- `workspaceId`;
- `userId`;
- `agentId`;
- `title`;
- `status`: active, archived, deleted;
- `source`: assistant_ui, mcp_client, custom_sdk;
- `latestMessageAt`;
- `createdAt`;
- `updatedAt`;
- `metadata` where applicable.

Validation rules:

- thread must belong to exactly one workspace and user;
- title fallback: first 80 characters of first user prompt or "New run";
- archived/deleted threads must not appear in default user-facing lists;
- deletion must be soft; hard delete only through retention job.

### 9.11. Conversation Message Contract

Required fields:

- `id`;
- `threadId`;
- `organizationId`;
- `workspaceId`;
- `userId`;
- `agentId`;
- `role`: user, assistant, tool, system;
- `contentParts`: list of typed content blocks;
- `textSummary`;
- `status`: pending, streaming, completed, failed, cancelled;
- `parentMessageId` where applicable;
- `branchId` where applicable;
- `sequenceNumber`;
- `createdAt`;
- `completedAt` where applicable;
- `metadata` where applicable.

Validation rules:

- sequence numbers must be unique and monotonic within a thread;
- completed messages must not be marked as streaming;
- failed messages must preserve partial content parts if available;
- assistant message must have at least one content part on completion;
- system messages must be non-user-visible in default message views.

### 9.12. Message Content Part Contract

Required fields:

- `type`: text, tool_call, tool_result, artifact_ref, capsule_ref, approval_ref, audit_ref, error, system_status;
- `text` where applicable;
- `toolName` for tool_call/tool_result types;
- `toolCallId` for tool_call/tool_result types;
- `artifactId` for artifact_ref type;
- `capsuleId` for capsule_ref type;
- `approvalId` for approval_ref type;
- `auditEventId` for audit_ref type;
- `data` where applicable;
- `warnings` where applicable;
- `evidence` where applicable;
- `status` where applicable.

Validation rules:

- tool_call parts must have toolName and toolCallId;
- entity-ref parts must have the corresponding entity ID;
- error parts must have text explaining the error;
- artifact_ref, capsule_ref and approval_ref must point to existing entities.

### 9.13. Stream Event Contract

Required fields:

- `event`: text_delta, tool_call_start, tool_call_delta, tool_result, capsule_ref, artifact_ref, approval_ref, error, done;
- `messageId`;
- `threadId`;
- `data`;
- `text` where applicable;
- `toolName` where applicable;
- `toolCallId` where applicable;
- `sequence`: monotonic integer starting from 0.

Validation rules:

- events must arrive in ascending sequence order;
- done event must be the final event in any stream;
- error event must terminate the stream and free resources;
- capsule_ref/artifact_ref/approval_ref events must include the entity id in data;
- text_delta events must have non-empty text.

### 9.14. Conversation Retention Requirements

| Data type | MVP / default expectation |
|---|---|
| Conversation threads | 7-30 days Free/Team, 90 days Business, custom Enterprise |
| Conversation messages | same as threads |
| Message content parts | same as messages |
| Attachments | shorter TTL unless attached to retained artifact |
| Redacted raw content | configurable per plan |

---

### 9.15. General Data Retention Requirements

| Data type | MVP / default expectation |
|---|---|
| Audit logs | 7-30 days Free/Team, 12 months Business, custom Enterprise |
| Tool sessions | 7 days Free/Team, 90 days Business, custom Enterprise |
| IaC artifacts | 30 days Free/Team, 12 months Business, custom Enterprise |
| Cost/security reports | 30 days Free/Team, 12 months Business, custom Enterprise |
| Raw cloud API outputs | Minimized and configurable where possible |
| Billing ledger | 3-7 years or jurisdiction-specific requirements |
| Payment provider events | 12 months to 3-7 years depending on plan/legal requirement |
| Invoices/receipts | According to tax/legal requirements |

---

## 10. Error Handling and Failure Behavior

### 10.1. Standard Error Categories

| Error category | Required behavior |
|---|---|
| Authentication failed | Reject request; no tool list or tool call execution |
| Authorization failed | Return denied response with role/capability reason where safe |
| Tool hidden by policy | Return hidden/denied response without revealing sensitive internals |
| Approval required | Return approval-required response and create/reuse approval request where appropriate |
| Insufficient balance | Return restricted-mode or payment-required response; allow billing dashboard/top-up actions |
| Capsule expired | Reject tool call and instruct client to recreate session/capsule |
| Policy engine unavailable | Deny by default |
| Model unavailable | Use configured fallback or ask clarification/reduce scope |
| Cloud provider API failure | Return partial result with explicit unavailable evidence |
| Audit write failure | Block mutating/future irreversible actions; allow safe diagnostic event path if possible |
| Thread not found | Return not-found response; provide list of available threads |
| Thread deleted | Return gone response; suggest creating new thread |
| Message sequence conflict | Reject append; return last known sequence and suggest client retry |
| Stream interrupted | Close SSE connection; preserve partial message; client may reconnect |
| Stream timeout | Close SSE connection with timeout error; client may retry with same thread |

### 10.2. User-Visible Error Requirements

- Errors must include stable reason codes for UI and client handling.
- Errors must include human-readable explanation suitable for non-expert technical users where possible.
- Blocked actions must identify the policy mode or billing state that caused the block.
- Error outputs must not leak credentials, raw secrets or hidden policy internals.

---

## 11. Dependencies and Third-Party Constraints

| Dependency | Constraint / risk | Required mitigation |
|---|---|---|
| MCP clients | Client capabilities and configuration differ | Compatibility matrix and one-call setup tests |
| AWS APIs / IAM / OIDC | Permissions and API availability affect discovery | Least-privilege templates and partial failure handling |
| LLM providers via configured routes | Latency, quality, cost and outages affect classification/routing | Fallback model and deterministic policy gates |
| Terraform/OpenTofu | Validation depends on templates, provider schemas and execution environment | Sandbox validation and command allowlist |
| GitHub | PR output model and app permissions not finalized | Separate GitHub integration design |
| Payment provider | Webhook semantics, refunds, tax/invoice responsibility vary | Idempotent processing and billing policy document |
| Cloud pricing data | Cost estimate quality depends on external pricing assumptions | Explicit assumptions and ranges |
| SIEM/log sinks | Export formats not defined | Future enterprise integration spec |

---

## 12. Security and Compliance Requirements

### 12.1. Access and Policy Requirements

- New workspaces must default to read-only mode.
- `apply`, `delete`, `iam.write`, `network.public_expose` and `secret.read` must be blocked by default.
- Mutating tools must not be shown to agents without explicit policy allowance.
- Any future cost impact above configured limit must require approval.
- Any operation creating public endpoint must require approval.
- Any IAM policy change must require approval.
- Policy engine failure must deny by default.

### 12.2. Risk Level Taxonomy

| Level | Description | Required behavior |
|---|---|---|
| L0 | Informational, docs/search/explain | Allowed if user has access |
| L1 | Read-only, list/read resources and cost | Allowed with read permission |
| L2 | Plan-only, simulation, Terraform plan-like behavior | Allowed without apply |
| L3 | Low-risk mutation, non-public staging resource | Approval required if ever enabled |
| L4 | High-risk mutation, IAM/VPC/public endpoint/production DB | Strict approval and policy pass if ever enabled |
| L5 | Destructive, delete/critical secret rotation/data exposure | Blocked by default |

### 12.3. Privacy and Data Protection

- Credentials must not be stored in plaintext.
- Prompts, tool inputs and outputs must be classified for sensitive data handling.
- Raw cloud API outputs must be minimized or stored only under explicit retention rules.
- Audit and billing data must support retention policies by plan.
- GDPR-aligned deletion/export requirements require downstream data governance design.
- SOC2 readiness is a roadmap requirement; formal compliance automation is not MVP scope.

---

## 13. Observability and Operational Requirements

### 13.1. Required Metrics

| Metric | Source | Visibility |
|---|---|---|
| Intent classification latency | AI runtime | Internal SLO dashboard |
| Tool routing latency | Router | Internal SLO dashboard |
| Tool Capsule creation latency | Capsule Manager | Internal SLO dashboard |
| Tool context reduction | Router/Capsule | Internal and customer-visible summary |
| Tool selection precision | Evaluation pipeline | Internal product quality dashboard |
| False dangerous tool exposure | Safety evaluation/audit | Critical safety metric |
| Blocked operations count | Policy Engine | Dashboard and audit |
| Cost warnings count | Cost Engine | Dashboard |
| Security findings count | Security Engine | Dashboard |
| Onboarding success/failure | Onboarding flow | Internal and support dashboard |
| Billing health / low balance | Billing Service | Customer-visible and internal |
| Prompt suggestion usage | Assistant UI runtime | Internal product-quality dashboard |
| Retry/edit-and-resend rate | Assistant UI runtime | Internal product-quality dashboard |
| Tool-card action CTR | UI analytics | Internal product-quality dashboard |
| Time to first useful result | Cross-service journey metric | Internal and product dashboard |

### 13.2. Required Logs and Traces

- request trace across gateway, classifier, router, policy, capsule and tool call;
- model call metadata without storing secrets;
- policy decision trace;
- billing entitlement decision trace;
- cloud connector call summary;
- IaC validation summary;
- approval workflow transitions;
- UI audit-sensitive actions.

### 13.3. Alerting Requirements

- alert on policy engine failure;
- alert on audit write failure;
- alert on elevated dangerous-tool exposure regression;
- alert on payment webhook processing failures;
- alert on model provider outage or high latency;
- alert on AWS connector permission drift for connected accounts;
- alert on high error rate in MCP Gateway.

---

## 14. Verification / Acceptance Criteria

### 14.1. MVP Acceptance Criteria

| ID | Criterion | Verification method |
|---|---|---|
| AC-001 | User can connect AWS account in read-only/plan-only mode. | AWS sandbox onboarding test |
| AC-002 | MCP-compatible client can connect successfully. | Client integration test |
| AC-003 | System creates Tool Capsule with constrained relevant tool surface. | End-to-end routing test |
| AC-004 | Dangerous tools are not exposed by default. | Safety regression suite |
| AC-005 | System generates Terraform/OpenTofu for at least one of three MVP templates. | Golden artifact test |
| AC-006 | System returns cost estimate and security summary. | Scenario test |
| AC-007 | Risky/mutating paths require approval state or remain blocked. | Governance workflow test |
| AC-008 | All meaningful actions are captured in audit log. | Audit completeness test |
| AC-009 | Billing dashboard shows plan, balance, usage and payment status. | UI acceptance test |
| AC-010 | Low-balance or insufficient entitlement restricts paid operations. | Billing restricted-mode test |

### 14.2. Validation Matrix

| Requirement area | Required validation |
|---|---|
| MCP Gateway | Protocol/contract tests with supported clients |
| Tool Registry | Schema validation, risk metadata completeness checks |
| Intent Classifier | Scenario-based eval dataset |
| Tool Router | Top-K precision, irrelevant-tool suppression, safety non-exposure tests |
| Policy Engine | Deny-by-default and approval-required scenario tests |
| Tool Capsule | TTL, max tools, hidden tool explanation, replay/audit tests |
| AWS Connector | Least-privilege integration tests in sandbox AWS account |
| IaC Engine | Template golden tests, validation command allowlist, no-apply safety test |
| Cost Engine | Estimate schema, budget comparison and cost-trap rules |
| Security Engine | IAM/public exposure/security group finding tests |
| Billing | Ledger invariants, webhook idempotency, restricted-mode tests |
| Dashboard | Scope filters, entity pages, policy explanations, drilldown paths |
| Audit | Event completeness, redaction and retention tests |
| Observability | SLO metrics and alert fire drills |

### 14.3. Release Blockers

The following must block MVP release until resolved or explicitly deferred:

- dangerous tools exposed by default;
- lack of audit record for tool routing or tool calls;
- plaintext cloud credentials in storage or logs;
- paid operations executing without entitlement/balance check;
- policy engine failure allowing actions;
- `apply` command path reachable in MVP/first commercial release;
- inability to connect at least one supported MCP client;
- generated IaC artifact cannot pass basic validation for at least one MVP template.

---

## 15. Open Technical Questions

| ID | Question | Owner / next artifact |
|---|---|---|
| OQ-001 | What exact MCP protocol version and client capability matrix are required for Claude Code, Cursor, VS Code and custom SDKs? | Client Integration Requirements |
| OQ-002 | What exactly does one-call onboarding install, modify, authenticate and uninstall across supported OS environments? | Client Integration Requirements |
| OQ-003 | Which roles exist in MVP and who can approve, manage policies, export audit logs and manage billing? | Roles & Permissions Matrix |
| OQ-004 | Is balance organization-only in MVP, or are workspace-level sub-balances required? | Billing Operations Policy |
| OQ-005 | What are failed payment, grace period, dunning, refund, chargeback, credit limit and minimum top-up rules? | Billing Operations Policy |
| OQ-006 | Which payment provider owns invoices/receipts/tax handling versus what Smart MCP stores internally? | Billing Operations Policy |
| OQ-007 | How exactly is GitHub PR output delivered: comment, check-run, summary artifact or PR body update? | GitHub Integration Spec |
| OQ-008 | What is the exact AWS integration model: direct AWS APIs, AWS-native MCP interoperability or hybrid? | AWS Connector Design |
| OQ-009 | Who can configure routing models: system admin, org admin, workspace admin or end user? | LLM Routing Policy |
| OQ-010 | Are intent classification, routing assistance and summarization one model pipeline or separate pipelines? | LLM Runtime Design |
| OQ-011 | What fallback model and outage behavior are required if selected model/provider is unavailable? | LLM Runtime Design |
| OQ-012 | What evaluation dataset and rubric define tool selection precision and successful plan generation? | Evaluation Spec |
| OQ-013 | What is the formal incident definition for false dangerous tool exposure? | Safety Evaluation Spec |
| OQ-014 | What raw cloud metadata is stored, summarized, redacted or discarded? | Data Governance Spec |
| OQ-015 | What are deletion/export/data residency requirements by plan? | Data Governance Spec |
| OQ-016 | Which dashboard views are MVP-critical versus beta/commercial only? | Admin Dashboard UX Spec |
| OQ-017 | Are admin and end-user dashboards unified by permissions or separate applications? | Admin Dashboard UX Spec |
| OQ-018 | What belongs to open-source core versus proprietary SaaS/enterprise modules? | Open-source Boundary Spec |
| OQ-019 | What support/SLA targets apply by plan? | Support and SLA Policy |
| OQ-020 | What SIEM/log export format and immutability guarantee are required for enterprise? | Enterprise Audit Spec |

---

## 16. Links to Related Artifacts

### Source Artifacts

- BRD: `docs/Smart_MCP_Cloud_Control_Plane_BRD.md`
- PRD: `docs/Smart_MCP_Cloud_Control_Plane_PRD.md`
- UI best practices: `docs/Smart_MCP_UI_Best_Practices_Report_ru.md`
- LLM chat UI/UX best practices: `docs/UI_Smart_MCP_LLM_Chats_UI_UX_Best_Practices_Report_ru.md`

### Recommended Downstream Artifacts

- Architecture Decision Records for major service boundaries;
- API and MCP contract specification;
- Roles & Permissions Matrix;
- Client Integration Requirements;
- AWS Connector Design;
- Billing Operations Policy;
- Data Governance and Privacy Model;
- LLM Routing and Model Policy;
- Evaluation and Safety Test Plan;
- Admin Dashboard UX Spec;
- GitHub Integration Spec;
- Open-source Core Boundary Spec;
- Operational Runbook and SLO document.

---

## 17. Model / Runtime Constraints

### 17.1. Model Selection

- MVP must support a system-configured list of intent/routing models in a similar cost range.
- Qwen is the default model choice per BRD/PRD.
- Qwen 3++, Deepseek 4, GLM and equivalent models are candidate options, subject to availability and quality/cost validation.
- The product must not require customers to bring their own model for MVP or early commercial stage.
- Future BYO model/private route must remain architecturally possible.

### 17.2. Model Runtime Boundaries

- Model output may assist classification, summarization and tool routing, but deterministic policy, RBAC, billing and risk gates are authoritative.
- Models must not receive plaintext credentials.
- Model prompts and outputs must be auditable at summary level without storing sensitive secrets.
- Model-generated tool recommendations must pass deterministic filters before Tool Capsule creation.

---

## 18. Evaluation and Validation Strategy

### 18.1. Required Evaluation Areas

| Area | Minimum evaluation requirement |
|---|---|
| Intent classification correctness | Scenario dataset covering architecture, IaC, cost, security, inventory, migration, troubleshooting and deployment plan intents |
| Constraint extraction | Provider, workload, budget, compliance and risk mode extraction checks |
| Tool selection precision | Top-K relevance scoring with irrelevant-tool suppression metric |
| Tool context reduction | Compare full registry exposure vs capsule exposure |
| Dangerous tool non-exposure | Regression suite ensuring L3-L5 tools are hidden/blocked by default |
| Output quality | Rubric for architecture, Terraform/OpenTofu, cost estimate and security summary usefulness |
| Fallback behavior | Model outage, low confidence, policy failure, billing failure and cloud API failure scenarios |
| Onboarding success | Supported client setup completion and connection verification |

### 18.2. Evaluation Gaps

The following are not defined in source documents and must be specified before engineering sign-off:

- evaluation datasets;
- scoring rubric for successful plan generation;
- formal definition of tool selection precision;
- formal definition of false dangerous tool exposure;
- acceptance thresholds for onboarding scripts;
- model fallback order and quality/cost thresholds.

---

## 19. Prompt / Tool Boundaries

### 19.1. Tool Exposure Rules

- Agents see only tools in the active Tool Capsule.
- Full Tool Registry must not be exposed to agents by default.
- Hidden tools must not be callable by name even if the agent guesses the name.
- Tool calls must be authorized against capsule, RBAC, policy, billing and audit gates.
- Tool descriptions exposed to agents must be minimal and context-efficient.

### 19.2. Prompt Boundary Rules

- Prompts must include task context, selected tool descriptions and policy mode only as needed.

### 19.3. Chat UX and generative UI boundaries

- The assistant thread must collect user intent and guide workflow transitions, but must not become the only surface for dense operational data.
- High-value machine outputs such as Tool Capsule summaries, cost estimates, security findings, approval requests and artifact availability must render in structured UI blocks rather than only in prose.
- Widgets/cards must complement the model response and must not duplicate the same content verbatim in both structured UI and message text.
- Prompt starters and follow-up suggestions must be broad, task-oriented and context-aware rather than niche or decorative.
- The system must not hide governance boundaries behind overly anthropomorphic assistant copy; blocked, hidden and approval-required states must remain explicit.
- Recovery UX must preserve the user prompt and any successful partial artifact whenever a downstream tool or model step fails.
- Prompts must not include cloud credentials, payment secrets or hidden policy internals.
- Prompt instructions must not ask the model to decide whether to bypass policy.
- Any model request involving cost/security output must preserve assumptions and evidence references.

---

## 20. Safety and Guardrails

### 20.1. Core Guardrails

| Guardrail | Requirement |
|---|---|
| Default mode | New workspace starts read-only |
| Dangerous tools | Hidden and blocked by default |
| Policy first | Policy filter before tool exposure |
| Billing first | Billable action entitlement check before execution |
| Audit first | Critical actions require audit event path |
| No apply | No direct cloud apply in MVP and first commercial release |
| Model bounded | Model cannot override deterministic gates |
| Uncertainty safe | Low confidence reduces capability or asks clarification |

### 20.2. Restricted Mode

Restricted mode must allow:

- free/read-only operations allowed by policy;
- viewing billing dashboard;
- adding payment method or top-up;
- viewing existing audit/history according to permissions;
- contacting support where available.

Restricted mode must block:

- paid reports;
- premium policy packs;
- extended retention activation;
- billable LLM-intensive routing beyond free allowance;
- any future mutating cloud operations.

---

## 21. Fallback and Human Override Logic

### 21.1. Required Fallback Logic

| Condition | Required fallback |
|---|---|
| Low intent confidence | Ask clarification or reduce to safer tool set |
| Policy service unavailable | Deny by default |
| Billing unavailable or insufficient | Restrict paid operations |
| Audit unavailable | Block mutating/future irreversible actions |
| Approval unavailable | Keep dangerous/risky actions blocked |
| Model unavailable | Use configured fallback or safe clarification path |
| Cloud API unavailable | Return partial result with explicit evidence gaps |

### 21.2. Human Override

Human override is not fully specified in the source documents. Until a Roles & Permissions Matrix and enterprise override policy exist, MVP must not implement override paths that bypass policy, audit or billing controls.

---

## 22. Operational Readiness Notes

Before MVP launch, engineering must have:

- MCP client compatibility matrix;
- AWS sandbox integration tests;
- policy and risk taxonomy codified;
- audit schema implemented and redaction-tested;
- billing ledger invariants tested;
- model evaluation suite baseline;
- no-apply command allowlist for IaC execution environment;
- basic SLO dashboard for gateway, classifier, router, capsule manager and billing;
- dashboard routes for Overview, Catalog, Tool Capsule, Audit, Billing and Policy Visibility;
- incident response path for dangerous-tool exposure or credential logging incidents.

---

## 23. Glossary

| Term | Meaning |
|---|---|
| MCP | Model Context Protocol, protocol for connecting AI applications to tools/resources/prompts |
| MCP Gateway | Smart MCP component exposing controlled MCP-compatible tool surface |
| Tool | Callable operation exposed to AI clients through MCP or SDK |
| Tool Registry | Full catalog of available tools and metadata |
| Tool Capsule | Session-specific constrained subset of tools with policy/risk boundaries |
| Smart Tool Router | Component selecting relevant tools for a request |
| Policy Engine | Component evaluating RBAC, risk, approval and access policies |
| Plan-only | Mode where system can generate plans/artifacts but not apply changes |
| Apply | Actual infrastructure mutation; out of scope for MVP and first commercial release |
| Audit Event | Record of request, decision, tool call, approval or billing action |
| Restricted Mode | Limited operation mode caused by billing or policy constraints |
| Tool Diet Score | Metric describing context/tool reduction from full registry to capsule |
