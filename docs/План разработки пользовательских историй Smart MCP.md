# План разработки пользовательских историй Smart MCP

**Дата:** 27 мая 2026  
**Режим:** planning only  
**Основание:** `docs/Smart_MCP_User_Journeys_User_Stories_ru.md`, BRD, PRD, TRD, UI best practices  
**Целевой результат реализации:** создать документ `docs/Smart_MCP_User_Stories_Development_Plan_ru.md` с roadmap разработки, зависимостями, фазами и mapping user stories -> epics/features.

## 1. Цель

Подготовить структурированный план разработки для 35 user stories из `Smart_MCP_User_Journeys_User_Stories_ru.md`, учитывая:

- технические зависимости между подсистемами;
- продуктовые зависимости между UX flows;
- ограничения MVP и first commercial release: AWS-first, Terraform/OpenTofu-first, read-only / plan-only / review-first, no direct cloud apply;
- необходимость единой governance model для dashboard, IDE/MCP clients, audit, billing и policies.

## 2. Ключевой принцип планирования

Разработка должна идти не по группам пользователей, а по общим platform capabilities, потому что разные personas используют одни и те же базовые объекты:

- Organization / Workspace / User / Agent;
- Cloud Account;
- Tool Registry;
- Tool Capsule;
- Policy Decision;
- Audit Event;
- Recommendation;
- Approval Request;
- IaC Artifact;
- Cost Estimate;
- Security Finding;
- Billing / Balance.

User stories должны быть реализованы через общие capability slices, а не через отдельные siloed dashboards для каждой роли.

## 3. Предлагаемая структура будущего документа в `docs/`

Во время implementation phase создать файл:

`docs/Smart_MCP_User_Stories_Development_Plan_ru.md`

Структура документа:

1. Executive summary.
2. Planning assumptions.
3. Dependency map.
4. Epic breakdown.
5. Story-to-epic mapping.
6. MVP / P1 / P2 roadmap.
7. Cross-cutting technical dependencies.
8. UI surface dependencies.
9. Integration dependencies.
10. Acceptance and verification strategy.
11. Delivery risks and sequencing notes.

## 4. Основные зависимости

### 4.1. Foundation dependencies

Эти компоненты должны быть спроектированы и частично реализованы до большинства user-facing историй:

1. **Tenant and identity foundation**
   - Organization, Workspace, User, Agent, Client Integration.
   - RBAC subject model.
   - Required for all stories.

2. **Cloud account connection foundation**
   - AWS IAM role/OIDC onboarding.
   - Cloud Account entity.
   - Read-only discovery permissions.
   - Required for SF-01, SF-02, SF-03, DP-05, FO-02, SE-05.

3. **Tool Registry**
   - Tool metadata, risk level, provider, category, supported modes, input/output schema.
   - Required before Smart Router and Tool Capsule.

4. **Policy Engine**
   - Deny-by-default behavior.
   - Risk levels L0-L5.
   - Hidden/blocked/approval-required decisions.
   - Required before exposing tools to agents.

5. **Audit Logger**
   - Request, routing, capsule, tool-call, policy, billing and approval events.
   - Required for Security, DevOps, Compliance and release safety.

6. **Billing / Entitlement Guard**
   - Plan, balance, ledger, restricted mode.
   - Required before paid report generation and usage-based operations.

### 4.2. AI/MCP workflow dependencies

1. **Intent Classifier** depends on identity/context and model configuration.
2. **Smart Tool Router** depends on Tool Registry, Policy Engine, RBAC and Intent Classifier.
3. **Tool Capsule Manager** depends on Router, Policy Engine, Audit Logger and TTL/session model.
4. **MCP Gateway** depends on Tool Capsule Manager and must expose only active capsule tools.
5. **IDE onboarding** depends on MCP Gateway and client integration configuration.

### 4.3. Planning/review engine dependencies

1. **IaC Engine** depends on template definitions and artifact storage.
2. **Cost Engine** depends on architecture/IaC inputs and cloud/resource assumptions.
3. **Security Review Engine** depends on IaC/cloud discovery data and policy rules.
4. **Recommendation Engine** depends on cost/security/IaC findings and ownership model.
5. **Approval Service** depends on policy decisions, findings, cost impact, audit and roles.

### 4.4. UI dependencies

1. Global scope filters should come early: org, workspace, cloud account, environment, service, agent, time.
2. Catalog and entity pages should be built before role-specific dashboards.
3. Tool Capsule detail is a critical MVP UI dependency for DevOps, Security and Developers.
4. Recommendations should be a first-class entity, not static cards.
5. Audit and Policy Visibility must exist before enabling broad beta usage.
6. Billing & Usage must exist before paid beta/commercial launch.

## 5. Epic breakdown

### Epic 0. Product and architecture alignment

Purpose: freeze boundaries and terms before implementation.

Includes:

- confirm no direct cloud apply in MVP/first commercial release;
- define supported MCP client matrix for MVP;
- define MVP roles and permissions;
- define organization-level balance as MVP default unless changed;
- define GitHub PR output mode or mark as P1 if unresolved.

Blocks:

- all implementation epics at detailed design level.

Recommended output:

- scope decisions appendix;
- role matrix draft;
- MVP capability matrix.

### Epic 1. Core platform foundation

Purpose: create shared tenant, identity, RBAC, audit and billing skeleton.

Includes:

- Organization / Workspace model;
- User / Agent identity;
- Cloud Account entity shell;
- RBAC primitives;
- Audit Event schema;
- Billing account / subscription / balance / ledger skeleton;
- stable reason code taxonomy for policy and errors.

Supports stories:

- SF-07;
- DP-05;
- DP-07;
- SE-01;
- SE-04;
- SE-07;
- FO-04;
- FO-07;
- DEV-02.

Dependencies:

- none besides architecture decisions.

### Epic 2. AWS onboarding and read-only discovery

Purpose: allow users to connect AWS safely and collect minimal planning/review data.

Includes:

- AWS IAM role/OIDC onboarding flow;
- least-privilege read-only templates;
- cloud account connection status;
- permission drift / partial failure handling;
- redaction/minimization of raw AWS metadata.

Supports stories:

- SF-01;
- SF-02;
- SF-03;
- DP-05;
- SE-05;
- FO-02;
- DEV-03.

Dependencies:

- Epic 1.

### Epic 3. Tool Registry, Policy Engine and Tool Capsule

Purpose: implement the governance core of Smart MCP.

Includes:

- Tool Registry with metadata and schemas;
- risk taxonomy L0-L5;
- policy filtering before tool exposure;
- hidden/dangerous tools by default;
- Tool Capsule creation, TTL, versioning and lifecycle decisions;
- selected/hidden tools and policy reasons;
- Tool Diet Score as P1 if not needed for MVP.

Supports stories:

- DP-02;
- DP-04;
- SE-01;
- SE-02;
- SE-04;
- DEV-01;
- DEV-02;
- SF-06.

Dependencies:

- Epic 1;
- initial tool taxonomy.

### Epic 4. Intent routing and MCP Gateway

Purpose: let MCP/IDE clients safely request cloud workflows through dynamic tool exposure.

Includes:

- Intent Classifier with provider/workload/budget/risk extraction;
- Smart Tool Router using hybrid routing;
- MCP-compatible `tools/list` from active Tool Capsule;
- MCP-compatible `tools/call` through auth, billing, policy and audit gates;
- deterministic errors for hidden, blocked, expired, unauthorized and low-balance calls;
- one-call onboarding scripts for supported clients as soon as gateway is stable.

Supports stories:

- SF-06;
- DP-02;
- DP-04;
- DP-07;
- DEV-01;
- DEV-02;
- DEV-05.

Dependencies:

- Epic 1;
- Epic 3.

### Epic 5. IaC planning and artifact generation

Purpose: generate safe plan-only infrastructure outputs for target workloads.

Includes:

- Terraform/OpenTofu templates for SaaS web app, AI backend, media upload app;
- architecture decision record generation;
- diagram spec as P1 unless cheap to include;
- safe validation command allowlist;
- no `apply` path;
- artifact storage and retrieval.

Supports stories:

- SF-01;
- SF-02;
- SF-03;
- SF-04;
- DP-01;
- DP-03;
- DEV-04;
- DEV-06;
- DEV-07.

Dependencies:

- Epic 1;
- Epic 2 for AWS context where needed;
- Epic 3 for plan-only mode and safety gates.

### Epic 6. Cost engine and FinOps workflows

Purpose: expose cost impact before changes and support cost/waste investigations.

Includes:

- monthly estimate contract;
- assumptions, ranges and confidence labels;
- budget comparison;
- cost traps: NAT Gateway, data transfer, overprovisioned DB, idle resources, snapshots;
- allocation by workspace/service/environment/owner where data exists;
- recommendations with expected savings and owner.

Supports stories:

- SF-02;
- SF-04;
- SF-05;
- SF-07;
- DP-01;
- DP-03;
- DP-06;
- FO-01;
- FO-02;
- FO-03;
- FO-04;
- FO-05;
- FO-06;
- DEV-06.

Dependencies:

- Epic 1;
- Epic 2 for discovery-based cost review;
- Epic 5 for proposed architecture cost estimates;
- ownership model from Epic 1.

### Epic 7. Security review and governance workflows

Purpose: detect IAM/network/public exposure risks and drive approval/review states.

Includes:

- severity-based security findings;
- IAM breadth checks;
- public S3/load balancer/security group checks;
- evidence and recommended action;
- policy-addressable findings;
- approval request entity and queue;
- no-apply release approval semantics as review/governance state.

Supports stories:

- SF-03;
- SF-04;
- SF-05;
- DP-01;
- DP-03;
- SE-03;
- SE-04;
- SE-05;
- SE-06;
- DEV-06.

Dependencies:

- Epic 1;
- Epic 2;
- Epic 3;
- Epic 5 for IaC review input.

### Epic 8. Dashboard shell, Catalog and Entity Pages

Purpose: provide common UI substrate before role-specific views.

Includes:

- app shell and navigation;
- global scope filters;
- global search foundation;
- Catalog for services, agents, cloud accounts and tool capsules;
- entity pages for service, agent, cloud account, tool capsule;
- ownership display;
- links to artifacts, audit, findings and recommendations.

Supports stories:

- SF-05;
- DP-04;
- DP-05;
- SE-01;
- DEV-03;
- DEV-07;
- FO-05.

Dependencies:

- Epic 1;
- Epic 2 for cloud account data;
- Epic 3 for capsule data;
- Epic 5/6/7 for artifacts/findings/recommendations.

### Epic 9. Role-aware dashboard views

Purpose: provide persona-optimized entry points without creating siloed product models.

Includes:

- Founder/CTO Overview;
- Platform/Fleet Overview;
- Security Overview / Identity & Access;
- Cost & Value Overview;
- Developer My Services view;
- shared cards/tables backed by common entities.

Supports stories:

- SF-03;
- SF-05;
- DP-05;
- SE-01;
- SE-06;
- FO-02;
- FO-04;
- FO-05;
- DEV-03.

Dependencies:

- Epic 8;
- data from Epics 2, 3, 6, 7.

### Epic 10. Recommendations, Approvals and Activity centers

Purpose: turn signals into action-oriented workflows.

Includes:

- Recommendations inbox with owner, impact, status, evidence and action path;
- Approvals queue with requester, agent, plan/diff, cost impact, findings and policy reason;
- Audit/Activity stream with filters by user, agent, workspace, action type and time;
- side-panel drilldowns.

Supports stories:

- SF-05;
- DP-03;
- DP-04;
- DP-06;
- SE-03;
- SE-04;
- SE-07;
- FO-03;
- DEV-05;
- DEV-06.

Dependencies:

- Epic 1;
- Epic 3;
- Epic 6;
- Epic 7;
- Epic 8.

### Epic 11. Billing and usage experience

Purpose: support SaaS monetization and prevent surprising restricted-mode states.

Includes:

- current plan;
- current balance;
- usage breakdown;
- forecast;
- low-balance alerts;
- payment status;
- ledger transaction list;
- billing export metadata;
- restricted-mode explanation.

Supports stories:

- SF-07;
- FO-04;
- FO-06;
- FO-07;
- DP-07.

Dependencies:

- Epic 1;
- payment provider integration decision;
- entitlement guard in Epic 4 for MCP paid calls.

### Epic 12. GitHub and PR workflow

Purpose: make plan/review-first outputs actionable in engineering workflows.

Includes:

- PR output mode decision: comment, check-run, summary artifact or PR body update;
- GitHub integration auth model;
- generated IaC/security/cost summary publishing;
- PR-ready artifacts and links back to Smart MCP dashboard.

Supports stories:

- DP-03;
- DEV-04;
- DEV-06;
- DEV-07;
- SF-03.

Dependencies:

- Epic 5;
- Epic 6;
- Epic 7;
- Epic 10.

Can be P1 if GitHub integration design is unresolved for MVP.

## 6. MVP/P1/P2 roadmap

### Phase 0. Alignment and architecture design

Goal: remove blockers before coding.

Scope:

- product boundary confirmation;
- role/RBAC matrix;
- supported MCP clients;
- AWS connection approach;
- billing entity model;
- GitHub output decision;
- initial evaluation scenarios.

Exit criteria:

- no unresolved blocker for foundation work;
- MVP capability matrix approved.

### Phase 1. MVP foundation

Goal: build safe substrate for all workflows.

Include:

- Epic 1: Core platform foundation;
- Epic 2: AWS onboarding/read-only discovery skeleton;
- Epic 3: Tool Registry, Policy Engine and Tool Capsule skeleton;
- basic Audit Logger;
- basic Billing/Entitlement Guard skeleton.

Primary story coverage:

- SF-01 partial;
- DP-02 partial;
- DP-04 partial;
- SE-01 partial;
- SE-02;
- SE-04 partial;
- DEV-01 partial;
- DEV-02 partial.

### Phase 2. MVP agent workflow

Goal: make constrained MCP/IDE cloud workflows functional.

Include:

- Epic 4: Intent routing and MCP Gateway;
- one-call onboarding for one primary client first, then additional clients;
- deterministic error responses;
- Tool Capsule lifecycle tests.

Primary story coverage:

- SF-06;
- DP-02;
- DP-04;
- DP-07 partial;
- DEV-01;
- DEV-02;
- DEV-05 partial.

### Phase 3. MVP planning/review outputs

Goal: produce useful architecture, IaC, cost and security outputs.

Include:

- Epic 5: one Terraform/OpenTofu MVP template first, then other templates;
- Epic 6: basic cost estimate and budget comparison;
- Epic 7: basic security findings;
- artifact storage.

Primary story coverage:

- SF-01;
- SF-02;
- SF-03 partial;
- SF-04 partial;
- DP-01;
- DP-03 partial;
- FO-01;
- DEV-04;
- DEV-06 partial;
- DEV-07 partial.

### Phase 4. MVP dashboard and governance UI

Goal: make system inspectable and usable by multiple roles.

Include:

- Epic 8: Dashboard shell, Catalog and Entity Pages;
- Tool Capsule detail;
- Audit/Activity base;
- Policy visibility base;
- Billing & Usage base.

Primary story coverage:

- SF-05 partial;
- SF-07;
- DP-04;
- DP-05 partial;
- SE-01;
- SE-04;
- FO-04 partial;
- FO-06;
- DEV-03;
- DEV-07.

### Phase 5. MVP action centers and beta readiness

Goal: make recommendations, approvals and activity operational enough for beta.

Include:

- Epic 10 minimal Recommendations inbox;
- Epic 10 minimal Approvals queue;
- audit filtering;
- security/cost review detail;
- beta evaluation scenarios.

Primary story coverage:

- SF-05;
- DP-03;
- DP-06 partial;
- SE-03;
- SE-05;
- FO-03 partial;
- DEV-05;
- DEV-06.

### P1. Commercial readiness

Include:

- complete billing ledger and payment webhooks;
- richer Cost & Value workflows;
- GitHub PR integration if not in MVP;
- role-aware dashboards;
- multi-template IaC maturity;
- more complete recommendations lifecycle;
- audit export baseline;
- client compatibility expansion.

Story coverage:

- FO-02;
- FO-03;
- FO-05;
- FO-07;
- SE-06;
- SE-07;
- DP-06;
- SF-04;
- all partial MVP stories completed.

### P2. Advanced control plane

Include:

- topology maps;
- policy simulation;
- what-if cost/security analysis;
- richer multicloud comparison;
- Azure/GCP connector expansion;
- deeper SIEM/log sink export;
- advanced enterprise policy packs.

Story coverage:

- advanced versions of SF-04, DP-05, SE-06, FO-05 and enterprise/compliance flows.

## 7. Story-to-phase mapping summary

### MVP-first stories

- SF-01, SF-02, SF-03, SF-05, SF-06, SF-07.
- DP-01, DP-02, DP-03, DP-04, DP-05, DP-07.
- SE-01, SE-02, SE-03, SE-04, SE-05.
- FO-01, FO-04, FO-06.
- DEV-01, DEV-02, DEV-03, DEV-04, DEV-05, DEV-06, DEV-07.

### P1-completion stories

- SF-04.
- DP-06.
- SE-06, SE-07.
- FO-02, FO-03, FO-05, FO-07.

### P2-enhancement candidates

- deeper multicloud comparison parts of SF-04;
- advanced fleet/topology parts of DP-05;
- advanced policy simulation parts of SE-06;
- advanced allocation/showback parts of FO-05.

## 8. Critical path

The highest-risk and most central dependency chain is:

1. Identity/RBAC/Audit foundation.
2. Tool Registry + Policy Engine.
3. Tool Capsule Manager.
4. MCP Gateway with capsule-based `tools/list`.
5. Intent routing.
6. AWS read-only connector.
7. IaC/Cost/Security engines.
8. Dashboard inspection surfaces.
9. Recommendations/Approvals/Billing maturity.

If this chain is delayed, most user stories remain blocked or only demo-level.

## 9. Suggested implementation order

1. Define canonical entities and contracts.
2. Implement audit-first request tracing.
3. Implement risk taxonomy and policy decisions.
4. Implement Tool Registry and Tool Capsule lifecycle.
5. Implement MCP Gateway constrained by Tool Capsule.
6. Implement AWS read-only connection.
7. Implement one template end-to-end: SaaS web app.
8. Add cost estimate and security findings to that template.
9. Build Tool Capsule detail UI and Audit/Activity UI.
10. Add Billing & Usage base.
11. Add Recommendations and Approvals.
12. Expand templates and role-aware dashboards.

## 10. Verification strategy

Each development slice should include verification linked to TRD validation areas:

- MCP Gateway: protocol/contract tests.
- Tool Registry: schema and risk metadata completeness tests.
- Router/Capsule: top-K relevance, hidden tool, TTL, lifecycle and policy tests.
- Policy Engine: deny-by-default and approval-required tests.
- AWS Connector: sandbox read-only integration tests.
- IaC Engine: golden artifact and no-apply command allowlist tests.
- Cost Engine: estimate schema, assumptions and budget comparison tests.
- Security Engine: IAM/public exposure scenario tests.
- Billing: ledger invariants, webhook idempotency and restricted-mode tests.
- UI: route acceptance, scope filters, entity pages, policy explanations and drilldown tests.
- Audit: completeness, redaction and retention tests.

## 11. Key risks

1. **Scope overload:** product spans MCP gateway, cloud, IaC, security, cost, billing and UI.
   Mitigation: build one end-to-end thin slice before expanding breadth.

2. **Approval ambiguity in no-apply release:** users may expect approvals to execute changes.
   Mitigation: define approval as review/governance/PR gate in MVP copy and UX.

3. **MCP client variability:** Claude Code, Cursor and VS Code-like clients may differ.
   Mitigation: support one primary client first, create compatibility matrix.

4. **Cost estimate trust:** estimates may be interpreted as invoices.
   Mitigation: always show assumptions, ranges and estimate labels.

5. **Policy bypass risk:** model/router output could expose wrong tools.
   Mitigation: deterministic policy filtering after model assistance and before capsule exposure.

6. **Dashboard silos:** role-aware views can diverge into separate products.
   Mitigation: shared entity model, shared scope filters, shared recommendations/audit objects.

## 12. Implementation deliverable

After plan approval, implementation should create:

`docs/Smart_MCP_User_Stories_Development_Plan_ru.md`

The document should be written in Russian and include:

- user-story development roadmap;
- dependency graph in prose/table form;
- epic breakdown;
- MVP/P1/P2 sequencing;
- mapping from all 35 user stories to epics/phases;
- verification strategy;
- risk notes.

No code changes are required for this task unless the user later asks to turn the plan into executable tickets, specs, or implementation artifacts.
