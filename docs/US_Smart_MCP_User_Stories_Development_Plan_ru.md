# План разработки user stories

# Smart MCP Cloud Control Plane

**Версия:** 0.1  
**Дата:** 27 мая 2026  
**Язык:** русский  
**Статус:** draft for engineering roadmap alignment  
**Основание:** `docs/Smart_MCP_User_Journeys_User_Stories_ru.md`, BRD, PRD, TRD, UI best practices  
**Тип артефакта:** Development roadmap / story-to-epic implementation plan

---

## 1. Title and Change History

| Версия | Дата | Изменение | Основание |
|---|---|---|---|
| 0.1 | 27 мая 2026 | Первичный roadmap разработки для 35 user stories | User stories v0.1, план `.kilo/plans/1779890803551-silent-knight.md` |

---

## 2. Executive Summary

Этот документ переводит 35 user stories Smart MCP Cloud Control Plane в исполнимый roadmap разработки. План группирует работы по общим platform capabilities, а не по отдельным persona dashboards, потому что SoloFounders, DevOps, Security, FinOps и Developers используют одни и те же базовые сущности: organization, workspace, cloud account, agent, tool capsule, policy decision, audit event, recommendation, approval request, IaC artifact, cost estimate, security finding и billing balance.

Цель roadmap — определить последовательность разработки, технические зависимости, MVP/P1/P2 границы и проверяемое покрытие user stories. Документ не заменяет BRD, PRD или TRD; он связывает их требования с practical delivery sequencing.

Ключевые ограничения MVP и первого commercial release:

- AWS-first cloud support.
- Terraform/OpenTofu-first IaC generation.
- Read-only / plan-only / review-first execution model.
- No direct cloud apply и no unattended provisioning.
- Approval в MVP трактуется как review/governance/PR gate, а не как разрешение на выполнение изменений в cloud.
- Dashboard, IDE/MCP clients, audit, billing и policies должны использовать единую governance model.

Backend framework - FastAPI, Python 3.14, 
DB - MongoDB + Atlas 
Frontend framework assistant-ui 


---

## 3. Planning Assumptions

| ID | Assumption | Влияние на разработку |
|---|---|---|
| A-01 | MVP строится вокруг AWS, но архитектура не должна блокировать Azure/GCP, DO, Alibaba connectors в P2. | Cloud connector interfaces проектируются отдельно от AWS-specific реализации. |
| A-02 | Direct apply отсутствует в MVP и первом commercial release. | IaC Engine генерирует artifacts, validation results и PR-ready summaries, но не выполняет `terraform apply`. |
| A-03 | Tool Capsule является центральным объектом безопасности и UX. | MCP Gateway, dashboard, audit, policy visibility и developer explanations должны ссылаться на одну capsule state model. |
| A-04 | Policy, RBAC, billing и audit gates являются deterministic controls. | LLM/router output может помогать с intent и relevance, но не может обходить policy decisions. |
| A-05 | UI должен быть entity-centric и role-aware, но не role-siloed. | Сначала строятся shared catalog, scope filters и entity pages, затем persona entry points. |
| A-06 | Cost estimates не являются invoices. | Cost UI и reports обязаны показывать assumptions, ranges, confidence labels и budget comparison. |
| A-07 | Billing & Usage нужны до paid beta/commercial launch. | Даже в MVP нужен skeleton balance/ledger/restricted-mode flow. |
| A-08 | GitHub PR workflow может быть P1, если способ публикации output не утвержден. | MVP должен хранить artifacts и summaries так, чтобы PR integration можно было добавить без переписывания engines. |

---

## 4. Dependency Map

### 4.1. Foundation Dependencies

| Dependency | Содержание | Блокирует |
|---|---|---|
| Tenant and identity foundation | Organization, Workspace, User, Agent, Client Integration, RBAC subject model | Все user-facing flows |
| Cloud account connection foundation | AWS IAM role/OIDC onboarding, Cloud Account entity, read-only permissions | SF-01, SF-02, SF-03, DP-05, FO-02, SE-05, DEV-03 |
| Tool Registry | Tool metadata, provider, category, risk level, supported modes, input/output schemas | Smart Router, Tool Capsule, MCP Gateway |
| Policy Engine | Deny-by-default, L0-L5 risk taxonomy, hidden/blocked/approval-required decisions | Tool exposure, approvals, security governance |
| Audit Logger | Request, routing, capsule, tool-call, policy, billing and approval events | Security flows, beta readiness, compliance evidence |
| Billing / Entitlement Guard | Plan, balance, usage, ledger, restricted mode | Paid reports, paid beta, safe degradation |

### 4.2. AI/MCP Workflow Dependencies

| Component | Depends on | Delivery note |
|---|---|---|
| Intent Classifier | Identity/context model, model configuration | Extracts provider, workload, budget, risk and desired mode. |
| Smart Tool Router | Tool Registry, Policy Engine, RBAC, Intent Classifier | Produces candidate tools, then deterministic filtering applies. |
| Tool Capsule Manager | Router, Policy Engine, Audit Logger, TTL/session model | Stores selected tools, hidden tools, policy reasons and lifecycle metadata. |
| MCP Gateway | Tool Capsule Manager, auth, billing, audit | Exposes only active capsule tools via MCP-compatible `tools/list` and `tools/call`. |
| IDE onboarding | MCP Gateway, client integration configuration | Starts with one primary client, then expands compatibility matrix. |

### 4.3. Planning and Review Dependencies

| Component | Depends on | Delivery note |
|---|---|---|
| IaC Engine | Template definitions, artifact storage, safety gates | Generates Terraform/OpenTofu outputs and validation metadata; no apply path. |
| Cost Engine | Architecture/IaC inputs, discovery data, resource assumptions | Produces monthly estimates with assumptions and budget comparison. |
| Security Review Engine | IaC/cloud discovery data, policy rules | Produces severity-based IAM/network/public exposure findings. |
| Recommendation Engine | Cost/security/IaC findings, ownership model | Converts signals into owner-assigned action items. |
| Approval Service | Policy decisions, findings, cost impact, audit, roles | Manages review/governance/PR gates without cloud execution. |

### 4.4. UI Dependencies

| UI dependency | Required timing | Rationale |
|---|---|---|
| Global scope filters | MVP foundation UI | Cost/security conclusions are unreliable without org, workspace, account, env, service, agent and time scope. |
| Catalog and entity pages | Before role-specific dashboards | Prevents siloed dashboards and creates shared navigation. |
| Tool Capsule detail | MVP | Critical for DevOps, Security and Developers to inspect tool exposure and policy decisions. |
| Recommendations as entity | MVP/P1 bridge | Recommendations must have owner, impact, status, evidence and action path. |
| Audit and Policy Visibility | Before broad beta | Required for trust, debugging and governance. |
| Billing & Usage | Before paid beta | Required for balance, usage, forecast, alerts and restricted-mode explanation. |

---

## 5. Epic Breakdown

### Epic 0. Product and Architecture Alignment

**Purpose:** зафиксировать границы и термины до detailed implementation.

**Scope:**

- Подтвердить no direct cloud apply для MVP/first commercial release.
- Определить supported MCP client matrix для MVP.
- Определить MVP roles и RBAC permissions.
- Подтвердить organization-level balance как MVP default, если не принято иное решение.
- Решить GitHub PR output mode или явно перенести его в P1.
- Подготовить MVP capability matrix и role matrix.

**Primary dependencies:** нет, кроме продуктовых решений.

### Epic 1. Core Platform Foundation

**Purpose:** создать общую tenant, identity, RBAC, audit и billing основу.

| Area | Delivery scope |
|---|---|
| Tenant model | Organization, Workspace, User, Agent, Client Integration |
| Access model | RBAC primitives, role matrix, subject/resource/action conventions |
| Cloud shell | Cloud Account entity shell and ownership fields |
| Audit | Audit Event schema, request correlation, redaction conventions |
| Billing skeleton | Billing account, subscription, balance, ledger primitives |
| Error taxonomy | Stable reason codes for policy, billing, RBAC and dependency failures |

**Supports stories:** SF-07, DP-05, DP-07, SE-01, SE-04, SE-07, FO-04, FO-07, DEV-02.

### Epic 2. AWS Onboarding and Read-only Discovery

**Purpose:** безопасно подключать AWS и собирать минимальные данные для planning/review.

| Area | Delivery scope |
|---|---|
| Connection | AWS IAM role/OIDC onboarding flow and status states |
| Permission model | Least-privilege read-only templates and permission diagnostics |
| Discovery | Minimal AWS inventory for account, service, cost/security context |
| Failure handling | Partial failure, permission drift, stale credentials and retry states |
| Data governance | Redaction and minimization of raw AWS metadata |

**Supports stories:** SF-01, SF-02, SF-03, DP-05, SE-05, FO-02, DEV-03.

**Depends on:** Epic 1.

### Epic 3. Tool Registry, Policy Engine and Tool Capsule

**Purpose:** реализовать governance core Smart MCP.

| Area | Delivery scope |
|---|---|
| Tool Registry | Tool metadata, schemas, provider/category labels, supported modes |
| Risk taxonomy | L0-L5 risk levels and dangerous tool classes |
| Policy filtering | Hidden, blocked, approval-required and allowed decisions before tool exposure |
| Tool Capsule | Creation, TTL, selected/hidden tools, versioning, lifecycle metadata |
| Explanations | Policy reasons and developer-facing blocked/hidden explanations |
| P1 candidate | Tool Diet Score if it is not needed for MVP acceptance |

**Supports stories:** SF-06, DP-02, DP-04, SE-01, SE-02, SE-04, DEV-01, DEV-02.

**Depends on:** Epic 1 and initial tool taxonomy.

### Epic 4. Intent Routing and MCP Gateway

**Purpose:** позволить MCP/IDE clients безопасно выполнять cloud workflows через dynamic tool exposure.

| Area | Delivery scope |
|---|---|
| Intent Classifier | Provider, workload, budget, risk and execution-mode extraction |
| Smart Tool Router | Hybrid selection of relevant tools constrained by policy and RBAC |
| MCP protocol | MCP-compatible `tools/list` and `tools/call` through active Tool Capsule |
| Guardrails | Auth, billing, policy and audit gates on every call |
| Safe errors | Deterministic errors for hidden, blocked, expired, unauthorized and low-balance calls |
| Client onboarding | One-call onboarding for one primary client, then compatibility expansion |

**Supports stories:** SF-06, DP-02, DP-04, DP-07, DEV-01, DEV-02, DEV-05.

**Depends on:** Epic 1 and Epic 3.

### Epic 5. IaC Planning and Artifact Generation

**Purpose:** генерировать safe plan-only infrastructure outputs.

| Area | Delivery scope |
|---|---|
| Templates | Terraform/OpenTofu templates for SaaS web app, AI backend and media upload app |
| Artifacts | Architecture decision records, IaC outputs, validation metadata and report links |
| Safety | Command allowlist for validation; explicit absence of `apply` path |
| Storage | Artifact storage, retrieval and traceability to service/workspace/agent/session |
| PR readiness | PR-ready summary format, with GitHub publication possibly deferred to P1 |

**Supports stories:** SF-01, SF-02, SF-03, SF-04, DP-01, DP-03, DEV-04, DEV-06, DEV-07.

**Depends on:** Epic 1, Epic 2 where AWS context is needed, Epic 3 for plan-only safety gates.

### Epic 6. Cost Engine and FinOps Workflows

**Purpose:** показывать cost impact до изменений и поддерживать cost/waste investigations.

| Area | Delivery scope |
|---|---|
| Estimates | Monthly estimate contract with ranges, assumptions and confidence labels |
| Budget context | Budget comparison and high-cost component breakdown |
| Cost traps | NAT Gateway, data transfer, overprovisioned DB, idle resources, snapshots |
| Allocation | Workspace, service, environment and owner allocation where data exists |
| Recommendations | Expected savings, owner, effort, evidence and status |
| Billing separation | Clear separation between cloud cost estimates and Smart MCP billing |

**Supports stories:** SF-02, SF-04, SF-05, SF-07, DP-01, DP-03, DP-06, FO-01, FO-02, FO-03, FO-04, FO-05, FO-06, DEV-06.

**Depends on:** Epic 1, Epic 2 for discovery-based review, Epic 5 for proposed architecture estimates, ownership model from Epic 1.

### Epic 7. Security Review and Governance Workflows

**Purpose:** выявлять IAM/network/public exposure risks и вести review/approval states.

| Area | Delivery scope |
|---|---|
| Findings | Severity-based security findings with evidence and recommended action |
| IAM checks | Broad IAM and privilege escalation risk checks |
| Public exposure | Public S3, load balancer and security group checks |
| Policy integration | Findings that can trigger policy-addressable states |
| Approval Service | Approval request entity, queue, evidence bundle and approver chain |
| No-apply semantics | Approval copy and states framed as review/governance/PR gate |

**Supports stories:** SF-03, SF-04, SF-05, DP-01, DP-03, SE-03, SE-04, SE-05, SE-06, DEV-06.

**Depends on:** Epic 1, Epic 2, Epic 3, Epic 5 for IaC review input.

### Epic 8. Dashboard Shell, Catalog and Entity Pages

**Purpose:** дать общий UI substrate до role-specific views.

| Area | Delivery scope |
|---|---|
| App shell | Navigation, layout, global scope filters and search foundation |
| Catalog | Services, agents, cloud accounts, tool capsules, policies and artifacts |
| Entity pages | Service, agent, cloud account and tool capsule pages |
| Ownership | Owner display and missing-owner signals |
| Context links | Links to artifacts, audit, findings, recommendations, approvals and billing context |

**Supports stories:** SF-05, DP-04, DP-05, SE-01, FO-05, DEV-03, DEV-07.

**Depends on:** Epic 1, Epic 2 for cloud account data, Epic 3 for capsule data, Epics 5-7 for artifacts/findings/recommendations.

### Epic 9. Role-aware Dashboard Views

**Purpose:** дать persona-optimized entry points без создания отдельных продуктовых моделей.

| View | Delivery scope |
|---|---|
| Founder/CTO Overview | Readiness, next best actions, budget/security/reliability summary |
| Platform/Fleet Overview | Workspaces, accounts, environments, services, policy gaps, anomalies |
| Security Overview | Effective access, risky actions, policy drift, exposure findings |
| Cost & Value Overview | Budget, forecast, waste, allocation, savings workflow |
| Developer My Services | Owned services, latest sessions, artifacts, cost/security feedback |

**Supports stories:** SF-03, SF-05, DP-05, SE-01, SE-06, FO-02, FO-04, FO-05, DEV-03.

**Depends on:** Epic 8 and data from Epics 2, 3, 6 and 7.

### Epic 10. Recommendations, Approvals and Activity Centers

**Purpose:** превратить cost/security/policy signals в action-oriented workflows.

| Area | Delivery scope |
|---|---|
| Recommendations inbox | Owner, impact, status, evidence, effort and action path |
| Approvals queue | Requester, agent, plan/diff, cost impact, findings and policy reason |
| Audit/Activity stream | Filters by user, agent, workspace, action type, policy decision and time |
| Drilldowns | Side panels from summary to evidence to action |
| Grouping | Repeated recommendation grouping by owner, service and pattern |

**Supports stories:** SF-05, DP-03, DP-04, DP-06, SE-03, SE-04, SE-07, FO-03, DEV-05, DEV-06.

**Depends on:** Epic 1, Epic 3, Epic 6, Epic 7 and Epic 8.

### Epic 11. Billing and Usage Experience

**Purpose:** поддержать SaaS monetization и предотвратить неожиданные restricted-mode states.

| Area | Delivery scope |
|---|---|
| Plan and balance | Current plan, balance, credits and usage summary |
| Forecast | Usage forecast and low-balance alerts |
| Ledger | Ledger transactions, payment status and invoice/receipt metadata |
| Restricted mode | Clear explanation and safe behavior when balance/entitlement is insufficient |
| Exports | Billing export metadata for finance workflows |

**Supports stories:** SF-07, DP-07, FO-04, FO-06, FO-07.

**Depends on:** Epic 1, payment provider integration decision and entitlement guard in Epic 4 for MCP paid calls.

### Epic 12. GitHub and PR Workflow

**Purpose:** сделать plan/review-first outputs actionable в engineering workflows.

| Area | Delivery scope |
|---|---|
| Output mode | Decision between PR comment, check-run, summary artifact or PR body update |
| Auth | GitHub integration auth model |
| Publishing | IaC, security and cost summary publishing |
| Traceability | Links from PR to Smart MCP artifacts, findings, approvals and audit |

**Supports stories:** SF-03, DP-03, DEV-04, DEV-06, DEV-07.

**Depends on:** Epic 5, Epic 6, Epic 7 and Epic 10.

**Phase note:** can be P1 if GitHub integration design is unresolved for MVP.

### Epic 13. Conversation Persistence and Streaming Chat

**Purpose:** сохранять диалоги пользователей с агентом, обеспечить streaming chat endpoint и thread history/resume UX.

| Area | Delivery scope |
|---|---|
| Conversation model | ConversationThread, ConversationMessage, MessageContentPart, StreamEvent domain models |
| InMemory repo | InMemoryConversationRepo с CRUD для threads и messages |
| Streaming endpoint | `POST /api/chat/stream` с SSE (Server-Sent Events) и событиями text_delta, tool_call_start, tool_result, capsule_ref, artifact_ref, done, error |
| Thread API | CRUD endpoints для threads и messages |
| Planning integration | `POST /api/control-plane/plan` сохраняет thread/messages при передаче `thread_id` |
| Streaming runtime | SSE parser в frontend, mapping stream events на assistant-ui parts |
| Thread list UI | Recent Runs list с rename/archive/delete, resume thread |
| MongoDB adapter (P1) | MongoConversationRepo с индексами и connection pool |
| Retention (P2) | TTL index, background job для hard delete, redaction pipeline |

**Supports stories:** SF-06, SF-07, DP-04, DEV-01, DEV-02, DEV-03, DEV-05, DEV-07.

**Depends on:** Epic 1 for tenant identity, Epic 3 for capsule model, Epic 4 for MCP gateway, Epic 8 for UI shell.

---

## 6. Story-to-Epic Mapping

| Story ID | Короткое название | Primary epic | Supporting epics | Target phase |
|---|---|---|---|---|
| SF-01 | Первый безопасный cloud plan | Epic 5 | Epic 2, Epic 3, Epic 8 | MVP Phase 3 |
| SF-02 | Архитектура под бюджет | Epic 5 | Epic 2, Epic 6 | MVP Phase 3 |
| SF-03 | Production-readiness review | Epic 7 | Epic 2, Epic 5, Epic 9, Epic 12 | MVP Phase 3 partial, P1 complete |
| SF-04 | Выбор между архитектурными вариантами | Epic 6 | Epic 5, Epic 7 | P1, P2 for deeper multicloud comparison |
| SF-05 | Понятный список next best actions | Epic 10 | Epic 6, Epic 7, Epic 8, Epic 9 | MVP Phase 5 |
| SF-06 | Self-serve onboarding в IDE/agent workflow | Epic 4 | Epic 3, Epic 13 | MVP Phase 2, P1 for streaming |
| SF-07 | Контроль расходов Smart MCP и cloud budget | Epic 11 | Epic 1, Epic 6 | MVP Phase 4 |
| DP-01 | Стандартизированный IaC blueprint | Epic 5 | Epic 6, Epic 7 | MVP Phase 3 |
| DP-02 | Контролируемый AI self-service | Epic 3 | Epic 4 | MVP Phase 2 |
| DP-03 | Review сгенерированного IaC перед PR | Epic 10 | Epic 5, Epic 6, Epic 7, Epic 12 | MVP Phase 5, P1 for GitHub publishing |
| DP-04 | Tool Capsule investigation | Epic 3 | Epic 4, Epic 8, Epic 10, Epic 13 | MVP Phase 2/4 |
| DP-05 | Fleet-level visibility | Epic 8 | Epic 2, Epic 9 | MVP partial, P1 complete |
| DP-06 | Автоматизация повторяющихся рекомендаций | Epic 10 | Epic 6, Epic 7 | MVP partial, P1 complete |
| DP-07 | Безопасная деградация при сбоях зависимостей | Epic 4 | Epic 1, Epic 11 | MVP Phase 2 partial, P1 complete |
| SE-01 | Effective access visibility | Epic 3 | Epic 1, Epic 8, Epic 9 | MVP Phase 4 |
| SE-02 | Скрытие dangerous tools по умолчанию | Epic 3 | Epic 4 | MVP Phase 1 |
| SE-03 | Approval с доказательствами | Epic 10 | Epic 7 | MVP Phase 5 |
| SE-04 | Расследование blocked или risky action | Epic 10 | Epic 1, Epic 3, Epic 7, Epic 8 | MVP Phase 4/5 |
| SE-05 | IAM и public exposure review | Epic 7 | Epic 2, Epic 5 | MVP Phase 5 |
| SE-06 | Policy drift monitoring | Epic 9 | Epic 7, Epic 10 | P1, P2 for policy simulation |
| SE-07 | Audit export readiness | Epic 10 | Epic 1 | P1 |
| FO-01 | Pre-change cost impact | Epic 6 | Epic 5 | MVP Phase 3 |
| FO-02 | Cost spike investigation | Epic 6 | Epic 2, Epic 9 | P1 |
| FO-03 | Waste recommendations inbox | Epic 10 | Epic 6 | MVP partial, P1 complete |
| FO-04 | Budget and spending limits control | Epic 11 | Epic 1, Epic 6, Epic 9 | MVP Phase 4 partial, P1 complete |
| FO-05 | Allocation по owner и service | Epic 6 | Epic 8, Epic 9 | P1, P2 for advanced allocation |
| FO-06 | Разделение cloud cost и Smart MCP billing | Epic 11 | Epic 6 | MVP Phase 4 |
| FO-07 | Billing ledger and exports | Epic 11 | Epic 1 | P1 |
| DEV-01 | Безопасный cloud workflow из IDE | Epic 4 | Epic 3, Epic 13 | MVP Phase 2, P1 for streaming |
| DEV-02 | Понимание скрытых и заблокированных tools | Epic 3 | Epic 1, Epic 4, Epic 13 | MVP Phase 2 |
| DEV-03 | Service context page | Epic 8 | Epic 2, Epic 9, Epic 13 | MVP Phase 4 |
| DEV-04 | IaC generation for feature delivery | Epic 5 | Epic 12 | MVP Phase 3 |
| DEV-05 | Debugging agent workflow | Epic 10 | Epic 4, Epic 13 | MVP Phase 5 |
| DEV-06 | Security/cost feedback before PR merge | Epic 7 | Epic 5, Epic 6, Epic 10, Epic 12 | MVP Phase 5, P1 for PR integration |
| DEV-07 | Быстрый доступ к runbooks и artifacts | Epic 8 | Epic 5, Epic 12, Epic 13 | MVP Phase 4, P1 for PR integration |

---

## 7. MVP / P1 / P2 Roadmap

### Phase 0. Alignment and Architecture Design

**Goal:** снять product/architecture blockers до разработки foundation.

| Scope | Exit criteria |
|---|---|
| Product boundaries, role/RBAC matrix, supported MCP clients, AWS connection approach, billing entity model, GitHub output decision, initial evaluation scenarios | MVP capability matrix approved; no unresolved blocker for Epic 1-3 implementation |

### Phase 1. MVP Foundation

**Goal:** построить безопасный substrate для всех workflows.

**Includes:** Epic 1, Epic 2 skeleton, Epic 3 skeleton, basic Audit Logger, basic Billing/Entitlement Guard skeleton.

**Primary story coverage:** SF-01 partial, DP-02 partial, DP-04 partial, SE-01 partial, SE-02, SE-04 partial, DEV-01 partial, DEV-02 partial.

**Exit criteria:** core entities exist; policy/risk taxonomy is enforceable; dangerous tools are hidden or blocked by default; audit events exist for request, policy and capsule lifecycle; billing guard can return restricted-mode decisions.

### Phase 2. MVP Agent Workflow

**Goal:** сделать constrained MCP/IDE cloud workflows functional.

**Includes:** Epic 4, one-call onboarding for one primary MCP client, deterministic error responses, Tool Capsule lifecycle tests.

**Primary story coverage:** SF-06, DP-02, DP-04, DP-07 partial, DEV-01, DEV-02, DEV-05 partial.

**Exit criteria:** active Tool Capsule controls `tools/list`; blocked/hidden/expired/unauthorized/low-balance responses are deterministic; every `tools/call` passes auth, billing, policy and audit gates.

### Phase 2.5. MVP Conversation Layer

**Goal:** добавить сохранение диалогов и streaming chat endpoint.

**Includes:** Epic 13 InMemory repo, SSE streaming endpoint, Thread/Messages API, thread list UI, integration с planning flow.

**Primary story coverage:** SF-06, SF-07, DP-04, DEV-01, DEV-02, DEV-03, DEV-05, DEV-07.

**Exit criteria:** `POST /api/chat/stream` возвращает валидные SSE события; thread CRUD работает; `/api/control-plane/plan` сохраняет thread/messages при передаче `thread_id`; UI thread list загружает и отображает предыдущие диалоги; streaming runtime подключается к assistant-ui через SSE parser.

### Phase 3. MVP Planning and Review Outputs

**Goal:** produce useful architecture, IaC, cost and security outputs.

**Includes:** Epic 5 for one Terraform/OpenTofu MVP template first, Epic 6 basic cost estimate and budget comparison, Epic 7 basic security findings, artifact storage.

**Primary story coverage:** SF-01, SF-02, SF-03 partial, SF-04 partial, DP-01, DP-03 partial, FO-01, DEV-04, DEV-06 partial, DEV-07 partial.

**Exit criteria:** one end-to-end template produces architecture recommendation, IaC artifact, validation metadata, cost estimate and security findings without any apply path.

### Phase 4. MVP Dashboard and Governance UI

**Goal:** сделать систему inspectable и usable для нескольких ролей.

**Includes:** Epic 8, Tool Capsule detail, Audit/Activity base, Policy Visibility base, Billing & Usage base.

**Primary story coverage:** SF-05 partial, SF-07, DP-04, DP-05 partial, SE-01, SE-04, FO-04 partial, FO-06, DEV-03, DEV-07.

**Exit criteria:** shared catalog and entity pages exist; scope filters are present; Tool Capsule detail explains selected/hidden tools and policy reasons; users can distinguish Smart MCP billing from cloud cost estimates.

### Phase 5. MVP Action Centers and Beta Readiness

**Goal:** сделать recommendations, approvals и activity operational enough для beta.

**Includes:** Epic 10 minimal Recommendations inbox, Epic 10 minimal Approvals queue, audit filtering, security/cost review detail, beta evaluation scenarios.

**Primary story coverage:** SF-05, DP-03, DP-06 partial, SE-03, SE-05, FO-03 partial, DEV-05, DEV-06.

**Exit criteria:** recommendations and approvals have owner, evidence and status; approval copy clearly states review/governance/PR gate semantics; audit filtering supports security and debugging scenarios.

### P1. Commercial Readiness

**Goal:** complete partial MVP stories and prepare paid/commercial usage.

**Scope:** complete billing ledger and payment webhooks, richer Cost & Value workflows, GitHub PR integration if deferred, role-aware dashboards, multi-template IaC maturity, complete recommendations lifecycle, audit export baseline and client compatibility expansion.

**Story coverage:** SF-04, DP-06, DP-07, SE-06, SE-07, FO-02, FO-03, FO-04, FO-05, FO-07 and all partial MVP stories.

### P2. Advanced Control Plane

**Goal:** expand from safe MVP control plane into advanced enterprise governance.

**Scope:** topology maps, policy simulation, what-if cost/security analysis, richer multicloud comparison, Azure/GCP connector expansion, deeper SIEM/log sink export, advanced enterprise policy packs.

**Story enhancement candidates:** advanced versions of SF-04, DP-05, SE-06, FO-05 and enterprise/compliance flows.

---

## 8. Cross-cutting Technical Dependencies

| Dependency | Why it is cross-cutting | Required before |
|---|---|---|
| Canonical entity model | Prevents dashboards, MCP flows, audit and billing from diverging | Epic 1 detailed design |
| Reason code taxonomy | Makes policy, billing, RBAC and dependency failures explainable | Epic 3 and Epic 4 |
| Audit correlation IDs | Allows request-to-tool-call-to-artifact traceability | Broad beta usage |
| Ownership model | Powers recommendations, cost allocation, approvals and entity pages | Epics 6, 8, 10 |
| Artifact model | Links architecture, IaC, cost, security and PR outputs | Epics 5, 8, 12 |
| Evaluation scenarios | Verifies intent routing, hidden tool behavior and output quality | MVP beta readiness |
| Redaction rules | Protect raw cloud metadata and audit exports | Epic 2 and Epic 10 |
| Restricted-mode behavior | Prevents billing/provider outages from enabling unsafe actions | Epic 4 and Epic 11 |

---

## 9. UI Surface Dependencies

| Surface | MVP role | Notes |
|---|---|---|
| App shell and navigation | Required | Must expose scope before detail. |
| Global scope filters | Required | Org, workspace, cloud account, environment, service, agent and time. |
| Catalog | Required | Shared entry point for services, agents, cloud accounts, tool capsules and artifacts. |
| Tool Capsule detail | Required | Shows active tools, hidden tools, policy reasons, TTL, lifecycle and tool-call timeline. |
| Service entity page | Required | Shows owner, repo/docs, environments, sessions, artifacts, cost snapshot and security risks. |
| Recommendations inbox | Required for beta | Recommendations are first-class objects, not static dashboard cards. |
| Approvals queue | Required for beta | Approval means review/governance/PR gate in no-apply model. |
| Audit/Activity stream | Required for beta | Must filter by user, agent, workspace, action type, policy decision and time. |
| Billing & Usage | Required for paid beta | Shows balance, usage, forecast, low-balance alerts, ledger basics and restricted-mode explanation. |
| Role-aware dashboards | MVP partial / P1 complete | Persona entry points must reuse shared entities and scope filters. |

---

## 10. Integration Dependencies

| Integration | Phase | Dependency | Notes |
|---|---|---|---|
| AWS read-only connector | MVP Phase 1-3 | Epic 1 identity and cloud account model | Start with least-privilege onboarding and minimal discovery. |
| MCP-compatible clients | MVP Phase 2 | Epic 4 gateway stability | Support one primary client first, then expand matrix. |
| Model provider | MVP Phase 2 | Intent classifier and evaluation scenarios | Provider failures must degrade to safe mode or block risky actions. |
| Payment provider | MVP/P1 | Epic 11 billing model | Webhook idempotency and ledger invariants are required before paid launch. |
| GitHub | P1 unless decided for MVP | Epic 5 artifacts, Epic 10 approvals, Epic 12 auth model | PR output can be comment, check-run, summary artifact or PR body update. |
| Audit export / SIEM sink | P1/P2 | Epic 10 audit filters and redaction | Baseline export before enterprise readiness; deeper sink integration later. |

---

## 11. Acceptance and Verification Strategy

| Area | Verification focus | Example acceptance checks |
|---|---|---|
| MCP Gateway | Protocol and contract behavior | `tools/list` returns only active capsule tools; `tools/call` rejects expired/blocked/unauthorized tools. |
| Tool Registry | Metadata completeness | Every exposed tool has provider, category, risk level, supported modes and schema. |
| Router/Capsule | Relevance and safety | Top-K selection is tested; hidden tools stay hidden; TTL and lifecycle transitions are audited. |
| Policy Engine | Deterministic enforcement | Deny-by-default works; approval-required cannot be bypassed by model output. |
| AWS Connector | Read-only integration safety | Sandbox tests confirm no write permissions and clear partial-failure handling. |
| IaC Engine | Artifact correctness and no-apply boundary | Golden artifact tests pass; validation allowlist excludes apply/provisioning commands. |
| Cost Engine | Estimate quality | Output includes assumptions, ranges, confidence label, high-cost components and budget comparison. |
| Security Engine | Finding quality | IAM breadth, public S3, public load balancer and permissive security group scenarios produce expected severities. |
| Billing | Ledger and restricted mode | Ledger invariants hold; webhook retries are idempotent; low balance triggers safe restricted behavior. |
| UI | User journey acceptance | Scope filters, entity pages, policy explanations, recommendations, approvals and drilldowns support MVP stories. |
| Audit | Completeness and redaction | Request, routing, policy, tool-call, approval, billing and artifact events are correlated and redacted. |
| AI eval | Agent workflow quality | Intent classification, dangerous-tool non-exposure, output usefulness and fallback behavior are evaluated per release. |

Each user story should have at least one testable counterpart: routing test, policy test, UI acceptance test, audit completeness test, billing/restricted-mode test, cost/security scenario test or artifact golden test.

---

## 12. Delivery Risks and Sequencing Notes

| Risk | Impact | Mitigation |
|---|---|---|
| Scope overload | Product spans MCP gateway, cloud, IaC, security, cost, billing and UI. | Build one end-to-end thin slice before expanding breadth. |
| Approval ambiguity in no-apply release | Users may expect approvals to execute changes. | Define approval as review/governance/PR gate in copy, UX and API states. |
| MCP client variability | Claude Code, Cursor and VS Code-like clients may differ. | Support one primary client first and maintain compatibility matrix. |
| Cost estimate trust | Estimates may be treated as invoices. | Always show assumptions, ranges, confidence and estimate labels. |
| Policy bypass risk | Model/router output could expose wrong tools. | Apply deterministic policy filtering after model assistance and before capsule exposure. |
| Dashboard silos | Role-aware views can diverge into separate products. | Use shared entity model, scope filters, recommendations, approvals and audit objects. |
| Billing surprise | Low balance or payment failure can interrupt workflows unexpectedly. | Show forecast, alerts, restricted-mode explanation and clear recovery path. |
| Discovery data sensitivity | Raw cloud metadata may include sensitive operational details. | Apply minimization, redaction and retention rules from the start. |

Recommended implementation order:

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

---

## 13. Coverage Checklist

| Persona group | Covered story IDs | Count |
|---|---|---:|
| SoloFounders / CTO small teams | SF-01, SF-02, SF-03, SF-04, SF-05, SF-06, SF-07 | 7 |
| DevOps / Platform engineers | DP-01, DP-02, DP-03, DP-04, DP-05, DP-06, DP-07 | 7 |
| Security engineers | SE-01, SE-02, SE-03, SE-04, SE-05, SE-06, SE-07 | 7 |
| FinOps / CFO | FO-01, FO-02, FO-03, FO-04, FO-05, FO-06, FO-07 | 7 |
| Developers | DEV-01, DEV-02, DEV-03, DEV-04, DEV-05, DEV-06, DEV-07 | 7 |
| **Total** | **35 user stories** | **35** |

Coverage status: all 35 story IDs from `docs/Smart_MCP_User_Journeys_User_Stories_ru.md` are mapped to at least one epic and one target phase.
