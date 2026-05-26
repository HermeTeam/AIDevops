# Product Requirements Document (PRD)

# Smart MCP Cloud Control Plane

**Версия:** 0.1  
**Дата:** 26 мая 2026  
**Язык:** русский  
**Статус:** draft for product, design and engineering handoff  
**Основание:** `docs/Smart_MCP_Cloud_Control_Plane_BRD.md`  
**Тип артефакта:** Full PRD / AI Feature PRD

---

## 1. Title and Change History

| Версия | Дата | Изменение | Основание |
|---|---|---|---|
| 0.1 | 26 мая 2026 | Первичная PRD-версия, сформированная на основе BRD | BRD v1.0 |

---

## 2. Overview / Product Context

Smart MCP Cloud Control Plane — продуктовый слой между AI-агентами и облачной инфраструктурой, который ограничивает, фильтрует и управляет набором cloud tools, доступных агенту в конкретной пользовательской задаче.

Продукт предназначен для сценариев, где AI-агент должен помогать с cloud planning, infrastructure review, security review, cost estimation и IaC generation, но не должен получать полный и неограниченный доступ к AWS/Azure/GCP APIs и опасным операциям.

На уровне продукта Smart MCP Cloud Control Plane должен:
- принимать запрос от MCP-compatible AI client или custom agent;
- понимать intent и ограничения задачи;
- выбирать минимальный релевантный набор tools;
- применять policy, risk and budget constraints;
- формировать session-specific Tool Capsule;
- возвращать пользователю и агенту артефакты уровня продукта: architecture recommendation, Terraform/OpenTofu output, cost estimate, security findings, approval summary и audit trace.

Текущий release intent:
- MVP и early commercial focus: AWS-first;
- режим работы: read-only / plan-only / review-first;
- первый commercial release не включает direct cloud apply.

---

## 3. Problem Statement

### 3.1. User Problem

Целевые пользователи хотят использовать AI-агентов для инфраструктурных задач, но сталкиваются с тремя системными проблемами:
- cloud complexity: слишком много сервисов, решений и инфраструктурных trade-offs;
- tool overload: AI-агенты перегружаются большими списками tools и выбирают их хуже;
- safety and governance risk: прямой доступ агента к cloud actions создаёт риск ошибок, перерасхода бюджета, misconfiguration и нарушения внутренних политик.

### 3.2. Why Now

Появление MCP как стандартного интерфейса подключения tools к AI-агентам, рост популярности coding agents и появление cloud-native MCP servers делают возможным новый продуктовый слой: не просто подключение tools, а governance-first orchestration для agent-to-cloud workflows.

### 3.3. Consequence of Not Solving

Если продукт не решает эту задачу, пользователи и организации будут вынуждены выбирать между двумя неудобными моделями:
- либо не использовать AI-агентов в cloud workflows вовсе;
- либо давать агентам слишком широкие и небезопасные инструменты без достаточного контроля, audit и approvals.

---

## 4. Goals and Success Metrics

### 4.1. Product Goals

1. Дать AI-агентам минимальный и релевантный набор cloud tools под конкретную задачу.
2. Снизить риск опасных, нерелевантных и ошибочных действий агента.
3. Сократить время до первого полезного результата в cloud planning и review workflows.
4. Обеспечить достаточный уровень audit, approvals и governance для early enterprise adoption.
5. Создать продуктовую основу для self-serve SaaS + enterprise expansion.

### 4.2. Success Metrics

Используются текущие метрики из BRD. Они сохраняются как provisional targets до определения measurement model.

| Metric | Target | Notes |
|---|---:|---|
| Time to first useful plan | < 15 minutes | from connected AWS account to first accepted result |
| Tool context reduction | > 80% | visible tool definitions reduction |
| Tool selection precision | > 85% | measurement method requires clarification |
| Successful plan generation rate | > 75% beta, > 90% mature | success definition requires clarification |
| False dangerous tool exposure | 0 critical incidents | incident taxonomy requires clarification |
| Approval completion rate | > 60% for actionable plans | definition of actionable plan requires clarification |
| Free-to-paid conversion | 5–15% | for early paid stage |
| ARR 12 months after commercial launch | $0.5M–2M | business planning target |

### 4.3. Metrics Gaps

The following metrics exist but are not yet fully operationalized:
- tool selection precision;
- successful plan generation rate;
- active agents;
- average time to first useful result;
- false dangerous tool exposure.

These gaps remain open and must be resolved before implementation of analytics dashboards and launch reporting.

---

## 5. Personas / User Segments

### 5.1. Primary Segments

1. **Technical founders / solo founders**
   Need a fast and safe way to design cloud architecture and receive production-minded IaC without becoming AWS specialists.

2. **Small SaaS CTOs / engineering leads**
   Need to reduce DevOps bottlenecks, improve infrastructure consistency and add guardrails around AI-assisted infra work.

3. **Platform engineers**
   Need to allow controlled self-service through AI agents without exposing direct cloud actions broadly.

4. **Security engineers**
   Need policy-aware exposure of tools, approvals, audit and risk controls around cloud operations.

5. **MSPs / cloud consultancies**
   Need to accelerate repeatable cloud planning and presales-oriented architecture generation for customers.

### 5.2. Secondary Segments

1. Enterprise IT / compliance teams.
2. Finance / FinOps stakeholders.
3. AI product teams with custom SDK agents.

---

## 6. User Stories / Primary Use Cases

### 6.1. Primary Use Cases

1. **AWS launch planning for SaaS or AI workload**
   User asks the system to propose architecture, generate Terraform/OpenTofu, estimate monthly cost and identify security issues.

2. **Cloud cost review**
   User asks the system to analyze likely reasons for bill growth and recommend next actions in read-only mode.

3. **Security review before deploy**
   User submits Terraform or PR context and wants risk findings, IAM/public exposure checks and a merge recommendation.

4. **Multicloud comparison**
   User wants a product-level recommendation on AWS vs Azure vs GCP based on workload, budget and operational complexity.

5. **Agent access governance**
   Admin wants to connect Claude Code, Cursor or VS Code to cloud tools in read-only / plan-only mode through a constrained MCP surface.

### 6.2. Representative Product-Level User Stories

1. As a technical founder, I want to ask an AI agent for a production-minded AWS architecture so that I can move from idea to infrastructure plan without deep AWS expertise.
2. As a platform engineer, I want developers to use AI agents for cloud planning without granting them dangerous tools so that self-service does not compromise governance.
3. As a security engineer, I want mutating or risky operations to require policy pass and approval so that AI-driven workflows remain auditable and controlled.
4. As a small SaaS CTO, I want the product to generate IaC, cost and security outputs in one flow so that infra review is faster and more consistent.
5. As a finance-aware operator, I want the system to warn about likely expensive choices before any change is executed so that cloud spend remains predictable.
6. As a user of Claude Code, Cursor or VS Code, I want one-call onboarding into the Smart MCP gateway so that I can start safely using cloud workflows with minimal setup friction.

---

## 7. Scope

### 7.1. In Scope

For MVP and early commercial release:
- AWS-first cloud support;
- MCP-compatible gateway;
- tool registry with metadata and risk labeling;
- intent classification and tool routing;
- Tool Capsule / virtual MCP session;
- read-only discovery;
- plan-only architecture and IaC generation;
- Terraform/OpenTofu generation for template-driven workloads;
- cost estimation;
- security review;
- approvals for mutating actions even if direct apply is not part of release scope;
- audit log and admin dashboard;
- one-call setup for Claude Code, Cursor and VS Code;
- custom SDK integration guideline;
- billing, balance and payment provider integration for SaaS monetization.

### 7.2. Out of Scope

For MVP and first commercial release:
- direct cloud apply from product workflows;
- unattended terraform apply;
- full autonomous production operations;
- complete Kubernetes/EKS day-2 operations;
- formal full compliance automation for SOC2/HIPAA/PCI;
- full multi-cloud parity;
- enterprise-grade IAM hierarchy beyond core RBAC;
- incident response platform;
- full observability platform;
- deep FinOps platform replacement.

### 7.3. Scope Clarification

Although the system retains approval concepts and risk classifications for mutating actions, MVP and the first commercial release are positioned as plan/review/PR-first. Approval workflows therefore exist primarily for:
- future compatibility;
- governance review surfaces;
- PR and workflow approval states;
- blocking unsafe actions even if direct apply is not exposed.

---

## 8. Assumptions and Dependencies

### 8.1. Assumptions

1. MCP adoption will continue across agent ecosystems.
2. Claude Code, Cursor and VS Code-related workflows are the most useful initial onboarding surfaces.
3. AWS-first is sufficient to validate demand before multi-cloud expansion.
4. Terraform/OpenTofu is sufficient as the initial IaC engine set.
5. Qwen-class models are acceptable default models for intent classification in early product stages.
6. Open-source core will materially improve trust and distribution.
7. Users value planning, review and governance before autonomous apply.

### 8.2. Dependencies

1. AWS IAM role / OIDC integration readiness.
2. Payment provider availability by geography.
3. MCP client compatibility differences.
4. GitHub integration for PR-centered workflows.
5. Availability and commercial stability of system-configured LLM providers.
6. Internal policy taxonomy and risk classification quality.

### 8.3. Open Dependency Risks

1. The product depends on external MCP clients whose configuration and capabilities may differ materially.
2. Cost estimation quality may depend on external pricing assumptions and cloud calculator integrations.
3. Customer trust may depend on clarity around credential handling, model routing and open-source scope.

---

## 9. Product Requirements / Feature Behavior

### 9.1. MCP Gateway

The product must:
- expose an MCP-compatible endpoint for AI clients and agents;
- support dynamic session-level tool lists;
- support tools/list and tools/call lifecycle;
- support structured outputs for tool results;
- support client notification of tool list changes where possible.

### 9.2. Tool Registry and Routing

The product must:
- maintain a tool catalog with metadata, versioning readiness and semantic index;
- classify tools by provider, risk level, required permissions, category and mutability;
- select top-K tools for the current task using hybrid search;
- apply policy filtering before exposing tools;
- hide dangerous tools by default;
- support context-budget-aware tool exposure.

### 9.3. Tool Capsule / Virtual Session

The product must:
- generate a session-specific Tool Capsule;
- expose only the selected tools to the agent;
- include session metadata, risk boundaries, hidden tools and active policy mode;
- have a finite lifetime;
- be visible to admin/users for audit purposes.

### 9.4. Intent Classification

The product must:
- classify task intent;
- extract cloud provider, workload type, budget and compliance context;
- detect ambiguity and request clarification when needed;
- support a system-configured list of models for intent classification;
- default to Qwen;
- allow future model list administration per organization or globally.

### 9.5. Cloud Planning and IaC Generation

The product must:
- support AWS read-only discovery and plan-oriented design flows;
- generate Terraform/OpenTofu outputs for typical startup workloads;
- support at least three MVP template classes: SaaS web app, AI backend, media upload app;
- produce architecture decision records;
- perform plan-like validation checks;
- support GitHub PR-oriented workflows.

### 9.6. Cost and Security Review

The product must:
- generate monthly cost estimates;
- highlight high-cost components and common cost traps;
- produce security findings with severity;
- check public exposure and IAM breadth;
- generate a combined review output that is actionable for the user.

### 9.7. Approval and Governance

The product must:
- default to read-only / plan-only modes for new workspaces;
- block dangerous actions by default;
- require policy pass and explicit approval for risky mutations conceptually, even if direct apply is not exposed in the first commercial release;
- keep all decisions auditable.

### 9.8. Audit and Admin Experience

The product must:
- log requests, selected tools, tool calls, output summaries and policy decisions;
- expose audit, sessions, policies, connected accounts and usage metrics in the dashboard;
- avoid logging plaintext customer secrets or credentials.

### 9.9. Billing and Balance

The product must:
- track usage and billable events;
- support subscription plans plus usage-based balance/credits;
- integrate with payment providers for activation and top-up;
- maintain ledger-based balance history;
- restrict paid actions when balance is insufficient according to policy;
- provide billing transparency: current balance, history, forecast and alerts.

### 9.10. Client Integrations

The product must:
- provide one-call onboarding scripts for Claude Code, Cursor and VS Code;
- provide a text integration guide and reference flow for custom SDK clients.

### 9.11. Product Requirement Gaps

The following behaviors are implied by the BRD but not fully specified for implementation handoff:
- exact dashboard views and their minimum content;
- one-call onboarding script responsibilities and supported environments;
- organization-level vs workspace-level balance behavior;
- approval flow UX when direct apply is not in release scope;
- how PR-based review integrates with GitHub permissions and app model;
- how multi-model selection is surfaced to the user/admin.

---

## 10. UX / Design Considerations

The product experience should optimize for low‑friction onboarding and high‑trust infrastructure review. The web application must deliver an intuitive, dashboard‑style interface comparable to Spot.io and other leading FinOps platforms. Key characteristics include:
- **Unified Cost & Security Dashboard**: Real‑time visualizations of cost breakdowns, security posture, and compliance status across cloud resources.
- **Interactive Drill‑Downs**: Users can click on high‑cost or high‑risk items to view detailed recommendations, historical trends, and remediation steps.
- **Policy & Tool Visibility**: Clear display of which tools are exposed, hidden, or restricted by policy, with inline explanations.
- **Onboarding Wizard**: Guided, step‑by‑step flow for connecting AWS accounts and configuring MCP clients, minimizing setup friction.
- **Role‑Based Views**: Tailored dashboards for founders, CTOs, platform engineers, and security teams, ensuring relevant information is front‑and‑center.
- **Export & Share**: Ability to export reports (PDF/CSV) and share dashboard snapshots with stakeholders.
These elements together enable users to quickly assess cost, security, and compliance at a glance while maintaining confidence in the platform’s governance controls.

### 10.1. UX Priorities

1. Minimize cognitive overhead during setup.
2. Make tool exposure understandable and inspectable.
3. Make policies, hidden tools and restrictions visible to the user/admin.
4. Keep cost and security warnings understandable to non-expert technical users.
5. Make billing and restricted mode legible and non-surprising.

### 10.2. Required Product Surfaces

At minimum, the PRD assumes these UX surfaces exist or will exist:
- onboarding flow for AWS connection and MCP client setup;
- Tool Capsule visibility surface;
- audit dashboard;
- billing dashboard;
- policy / access management view;
- approval/review queue or equivalent status surface.

### 10.3. UX Unknowns

1. It is not yet specified whether onboarding is CLI-first, browser-first, or mixed.
2. It is not yet specified whether admin and end-user dashboards are unified or separated.
3. It is not yet specified which dashboard views are MVP-critical versus beta-only.

---

## 11. Non-Functional Expectations at Product Level

The product should meet the following product-level expectations:
- secure handling of secrets, credentials and cloud access;
- strong tenant isolation for SaaS;
- reliable deny-by-default policy behavior;
- clear graceful degradation when cloud APIs or models fail;
- audit immutability preference for critical events;
- p95 performance targets from BRD for routing, capsule creation and dashboard loads.

### 11.1. Product-Level Reliability Expectations

If a critical dependency fails:
- policy engine failure => deny by default;
- audit write failure => no mutating or billable irreversible action proceeds;
- approval failure => dangerous actions stay blocked;
- tool router uncertainty => ask clarification or reduce scope to safer mode.

---

## 12. Risks and Trade-offs

### 12.1. Product Risks

1. Scope expansion across gateway, governance, IaC, billing and open-source layers may reduce focus.
2. Per-cloud providers may build native alternatives.
3. Generic MCP gateways may commoditize part of the routing layer.
4. Tool selection or result summarization errors may reduce trust.
5. Ambiguity around apply behavior may create messaging and UX inconsistencies.

### 12.2. Product Trade-offs

1. AWS-first focus improves speed to market but delays multi-cloud parity.
2. Plan-only commercial scope improves safety but may disappoint users expecting full execution.
3. System-configured models simplify UX but reduce customer BYO-model flexibility in early stages.
4. Open-source core may improve trust but complicate packaging and monetization.

---

## 13. Release Criteria / Launch Considerations

### 13.1. MVP Release Criteria

Before MVP can be considered ready, the following should be true:
- AWS account can be connected in read-only / plan-only mode;
- MCP-compatible client can connect successfully;
- system creates Tool Capsules with a constrained relevant tool surface;
- dangerous tools are not exposed by default;
- Terraform/OpenTofu output works for one of the three core templates;
- cost estimate and security summary are available;
- all actions are captured in audit logs;
- beta users confirm meaningful time savings;
- at least 5 teams show paid intent after beta.

### 13.2. Commercial Launch Intent

The first commercial release is expected to be:
- self-serve onboarding oriented;
- plan/review/PR-first;
- billing-enabled;
- GitHub/GitHub Marketplace oriented;
- still not exposing direct cloud apply.

### 13.3. Launch Gaps

The following launch-readiness items remain undefined:
- support and SLA expectations by plan;
- definition of beta exit gate;
- rollout and migration strategy from beta to paid;
- success threshold for onboarding scripts;
- enterprise readiness baseline for compliance-sensitive customers.

---

## 14. Open Questions

### 14.1. Product Definition Questions

1. What is the final canonical product boundary for v1: governance layer only, or governance + IaC + billing bundled as a single product surface?
2. What are the must-have dashboard views for MVP versus beta versus commercial launch?
3. What exact user journey is the primary onboarding path: CLI-only, web-first, or hybrid?
4. What is the product rule for organization-level versus workspace-level balances?
5. How should approvals appear in UX when direct apply is not part of release scope?

### 14.2. Design and Workflow Questions

1. What exactly does one-call onboarding script install or configure for Claude Code, Cursor and VS Code?
2. Which operating systems and developer environments are explicitly supported in MVP?
3. How should users inspect hidden tools, restricted tools and policy reasons?
4. How should GitHub PR output be displayed: comment, check-run, summary artifact, or pull request body update?

### 14.3. AI / Model Questions

1. Who can configure the allowed intent models: system only, admin, or workspace admin?
2. Is model choice user-level, org-level, workspace-level or request-level?
3. What is the fallback behavior if the selected model is unavailable?
4. Is the same model used for intent classification, tool routing assistance and summarization, or are these separate product-level capabilities?

### 14.4. Billing Questions

1. What are the billing rules for failed payment, grace period and dunning?
2. What are the refund and chargeback policies?
3. What is the minimum top-up amount and which currencies are supported?
4. Are invoices and receipts generated only by the payment provider or also by the product?

### 14.5. Enterprise / GTM Questions

1. What is the minimum compliance baseline for enterprise beta?
2. Will there be a product-led self-hosted community edition?
3. How deep should AWS-native MCP interoperability go versus direct cloud integrations?
4. What exactly is open-source core, and what remains proprietary?

---

## 15. Links to Downstream Artifacts

### Existing Artifact
- BRD: `docs/Smart_MCP_Cloud_Control_Plane_BRD.md`

### Recommended Next Artifacts
- TRD for technical architecture, interfaces and verification logic.
- Roles & Permissions Matrix.
- Primary User Journeys spec.
- Admin Dashboard UX spec.
- Billing Operations Policy.
- Client Integration Requirements spec.
- KPI Definitions appendix.
- Launch readiness checklist.

---

## 16. Expected Model Behavior

Because this is an AI/LLM-enabled product, model behavior is part of the product requirement.

The system is expected to:
- infer user intent from cloud-related requests;
- extract provider, workload, budget and governance constraints;
- help select relevant tools while preserving policy boundaries;
- support summarization of cloud planning, cost and security outputs into user-comprehensible artifacts.

The system is not expected in MVP or first commercial release to:
- autonomously apply cloud changes;
- bypass policy constraints;
- expose dangerous tools by default.

---

## 17. Evaluation Strategy

The BRD defines targets, but the evaluation framework is still incomplete.

### 17.1. Minimum Evaluation Areas

1. Intent classification correctness.
2. Tool selection precision and irrelevant-tool suppression.
3. Safety behavior: dangerous tool non-exposure.
4. Quality of architecture + IaC + cost + security output bundle.
5. Time to first useful result.
6. Onboarding success for supported MCP clients.

### 17.2. Evaluation Gaps

The following still need explicit definition:
- evaluation datasets or scenarios;
- scoring rubric for successful plan generation;
- criteria for tool selection precision;
- incident definition for dangerous tool exposure;
- acceptance thresholds for onboarding scripts.

---

## 18. Safety and Guardrails

The product must operate under governance-first rules.

### 18.1. Core Guardrails

1. New workspaces default to safer modes.
2. Dangerous tools are hidden by default.
3. Policy filtering occurs before tool exposure.
4. Risky actions require stronger controls.
5. If policy or audit systems fail, the system degrades safely.
6. Billing-sensitive actions must respect balance and subscription state.

### 18.2. Safety Gaps

1. The exact product meaning of approval in a no-apply commercial release needs clarification.
2. The taxonomy of dangerous operations and policy violations needs implementation-facing codification.
3. The exact user-visible explanation strategy for blocked actions is not yet specified.

---

## 19. Observability and Runtime Feedback Loops

The product should observe and expose:
- tool exposure and usage;
- blocked operations;
- audit events;
- cost warnings;
- model-driven routing performance;
- onboarding success and failures;
- billing and balance health.

### Observability Gaps

1. Event schema and analytics dimensions are not defined.
2. Metric ownership and dashboard ownership are not defined.
3. It is not yet specified which runtime feedback loops are internal only versus customer-visible.

---

## 20. Human-in-the-Loop / Fallback Logic

The product should preserve human review in sensitive paths.

### Required HITL / Fallback Behavior

1. Ask clarification when intent confidence is low.
2. Reduce capability exposure when uncertainty is high.
3. Require approval or explicit review states for risky flows.
4. Block actions when policy, audit or approval systems are unavailable.
5. Restrict paid operations when billing prerequisites are not met.

### Fallback Gaps

1. It is not yet defined who can approve what by role.
2. It is not yet defined how fallback appears in UX for MCP clients versus dashboard users.
3. It is not yet defined whether manual override exists for enterprise environments.

---

## 21. Handoff Notes for Design and Engineering

### Design Handoff Priorities

1. Define primary onboarding journey.
2. Define dashboard information architecture.
3. Define Tool Capsule inspection UX.
4. Define blocked-action and low-balance UX.
5. Define approval state UX in a no-apply release model.

### Engineering Handoff Priorities

1. Normalize product scope around plan/review-first flows.
2. Resolve balance model ownership and billing entity behavior.
3. Define supported MCP client configuration model.
4. Define evaluation and analytics schema for product metrics.
5. Translate FR set into epics and delivery increments.

---

## 22. Assumptions Register

| Assumption | Current Status | Notes |
|---|---|---|
| AWS-first is sufficient for MVP validation | Assumption | Needs validation through beta adoption |
| Terraform/OpenTofu is enough for v1 IaC needs | Assumption | CDK/Pulumi deferred |
| Qwen can be the default routing model | Assumption | Needs quality and cost validation |
| Open-source core improves trust and adoption | Assumption | Packaging remains unresolved |
| Users will accept plan/review-first commercial scope | Assumption | Needs validation in beta and sales conversations |

---

## 23. Release Readiness Checklist

- [ ] Primary onboarding journey defined and approved.
- [ ] Tool exposure policy behavior specified for end users and admins.
- [ ] Dashboard MVP scope fixed.
- [ ] Billing operations policy defined.
- [ ] KPI definitions completed.
- [ ] Evaluation framework defined.
- [ ] Open-source core boundary documented.
- [ ] Enterprise baseline assumptions reviewed.
- [ ] Apply vs plan-only language fully unified across downstream specs.
