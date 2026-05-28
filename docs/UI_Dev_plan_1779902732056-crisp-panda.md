# План разработки UI для реализованного функционала Smart MCP

## 1. Цель

Разработать MVP UI поверх уже реализованного backend vertical slice Smart MCP Cloud Control Plane, опираясь на `docs/UI_Smart_MCP_UI_Best_Practices_Report_ru.md` и используя frontend framework `assistant-ui`.

UI должен визуализировать текущий backend flow:

- AWS read-only onboarding shell.
- Planning prompt.
- Intent classification result.
- Tool Capsule with selected/hidden tools and TTL.
- MCP-like `tools/list` and `tools/call`.
- Artifact bundle: ADR, Terraform, validation, cost estimate, security findings.
- Audit stream.
- Billing summary.
- Approval-as-governance request.

Основной принцип MVP: не пытаться построить весь dashboard сразу, а создать governance-first UI, который делает backend-срез понятным, проверяемым и демонстрационным.

## 2. Контекст и ограничения

### 2.1. Текущее backend API

Доступные endpoints:

- `GET /health`
- `POST /api/cloud-accounts/aws/connect`
- `POST /api/control-plane/plan`
- `GET /mcp/tools/list/{capsule_id}`
- `POST /mcp/tools/call/{capsule_id}`
- `GET /api/tool-capsules/{capsule_id}`
- `GET /api/artifacts/{artifact_id}`
- `GET /api/audit-events`
- `GET /api/billing/summary`
- `POST /api/approvals`

### 2.2. Текущие backend ограничения

- Нет list endpoint для cloud accounts, capsules, artifacts, approvals.
- Нет live AWS discovery.
- Нет MongoDB persistence adapter.
- Нет streaming chat endpoint.
- Нет полноценной role-aware dashboard data aggregation.

UI MVP должен работать с этими ограничениями:

- хранить текущий run/capsule/artifact в client state;
- загружать детали через existing `get by id` endpoints;
- использовать `audit-events` как системную activity source;
- не обещать live cloud state там, где backend сейчас возвращает scaffold/synthetic summary.

## 3. Выбранный frontend delivery model

### 3.1. Приложение

Создать отдельный frontend workspace в `frontend/`:

- Vite
- React
- TypeScript
- `assistant-ui`
- Tailwind CSS + CSS variables/design tokens
- shadcn-compatible component approach для `assistant-ui` thread components
- TanStack Query для server state
- Vitest + Testing Library для unit/integration tests
- Playwright для smoke E2E

### 3.2. Почему SPA, а не Next.js

Выбрать SPA, потому что:

- текущий backend уже отдельный FastAPI service;
- SSR не нужен для внутреннего control plane MVP;
- Vite быстрее и проще для локальной разработки;
- routing/data fetching можно держать в клиентском слое;
- assistant-ui работает как React runtime/component layer.

### 3.3. Assistant-ui роль

Использовать `assistant-ui` не как декоративный chat widget, а как основную agent workflow поверхность:

- Thread для prompt-driven planning flow.
- Custom runtime/adapter, который отправляет пользовательский prompt в `POST /api/control-plane/plan`.
- Assistant message, который показывает summary artifact bundle.
- Tool UI components через `makeAssistantToolUI` для отображения tool calls:
  - `planning.generate_architecture`
  - `aws.read_inventory`
  - `iac.generate_terraform`
  - `cost.estimate_monthly`
  - `security.review_plan`
  - `governance.create_approval`

Если полноценный runtime adapter окажется избыточным на первом шаге, допустимо начать с controlled thread-like page, но компоненты и структура должны быть совместимы с `assistant-ui` migration.

## 4. Информационная архитектура MVP UI

Опираясь на UI best practices report, MVP должен быть entity-centric, scope-driven, policy-transparent и action-oriented.

### 4.1. Основной layout

Общий shell:

- Left navigation.
- Sticky top scope bar.
- Main content area.
- Right evidence/activity drawer или details panel.

Top scope bar:

- Workspace: `Founding Workspace`.
- Cloud: `AWS`.
- Environment: `Plan-only MVP`.
- Mode badge: `plan-only`.
- Search input, disabled или local filter в MVP.
- Billing/restricted mode badge.

Left navigation MVP:

- Overview
- Agent Run
- Catalog
- Tool Capsules
- Artifacts
- Approvals
- Activity / Audit
- Billing
- Policies

### 4.2. MVP surfaces

#### Surface 1: Overview

Purpose: executive/governance-first summary.

Widgets:

- Current mode: `plan-only`, `no direct apply`.
- Billing balance and restricted mode.
- Last planning run summary.
- Visible vs hidden tools count.
- Cost estimate range.
- Security findings count by severity.
- Latest audit events.
- Next actions.

Acceptance:

- Пользователь за 10 секунд понимает состояние текущего workspace.
- Badges не кодируют смысл только цветом, всегда есть текст.
- Есть переходы к capsule, artifact, audit, approval.

#### Surface 2: Agent Run / Assistant Thread

Purpose: основной prompt-driven workflow.

Components:

- Assistant thread panel.
- Prompt examples:
  - `Deploy FastAPI + Postgres + Redis + S3 uploads on AWS under $300/month`
  - `Plan a public media upload service on AWS under $250/month`
  - `Plan an AI backend on AWS under $500/month`
- AWS account connect card before first run.
- Run result summary card after planning.
- Tool action buttons for selected capsule tools.
- Tool call result cards.

Assistant response structure:

- Intent summary.
- Risk boundaries.
- Capsule id and TTL.
- Artifact summary.
- Cost/security summary.
- Recommended next actions.

Acceptance:

- Prompt submission calls `/api/control-plane/plan`.
- UI stores returned `capsule.id` and `artifact.id`.
- `tools/list` is loaded for active capsule.
- Tool calls use `/mcp/tools/call/{capsule_id}`.
- Hidden dangerous tools are never shown as callable actions.

#### Surface 3: Catalog

Purpose: minimal entity catalog.

MVP catalog sections:

- Cloud accounts: current connected AWS account from latest connect response and audit events.
- Tool capsules: current/latest capsule from client state.
- Artifacts: current/latest artifact from client state.
- Agents: seeded agent label `Claude Code` until backend list endpoints exist.

Acceptance:

- Catalog is entity-centric, not just raw JSON.
- Each entity has owner/mode/status badges.
- Missing list endpoints are handled explicitly with empty-state copy.

#### Surface 4: Tool Capsule Detail

Purpose: policy transparency and governance evidence.

Sections:

- Header: capsule id, session id, policy mode, expiry, workload type.
- Selected tools table:
  - name
  - provider
  - category
  - description
- Hidden tools table:
  - name
  - reason code
  - human reason
- Risk boundaries:
  - `no_direct_apply`
  - `dangerous_tools_hidden`
  - `audit_required`
- Intent classification panel:
  - intent
  - provider
  - workload
  - budget
  - confidence
  - ambiguity flags

Acceptance:

- UI явно объясняет, почему tools скрыты.
- `aws.apply_terraform` и `aws.delete_resource` видны только в hidden list, не в action list.
- Expired capsule state визуально отделяется и блокирует tool calls.

#### Surface 5: Artifact Detail

Purpose: summary -> evidence -> action для generated plan.

Tabs:

- Summary / ADR.
- Terraform.
- Validation.
- Cost.
- Security.

Details:

- ADR summary card.
- Terraform code block with copy button.
- Validation checklist.
- Cost range with assumptions and high-cost components.
- Budget comparison badge.
- Security findings table with severity, affected entity, evidence, recommended action.
- CTA: create approval request.

Acceptance:

- Cost estimate clearly marked as `estimate_only`, not invoice.
- Terraform UI states `No apply path`.
- Findings always show evidence and action.

#### Surface 6: Approvals

Purpose: governance-only approval queue.

MVP behavior:

- Form or CTA creates approval via `POST /api/approvals`.
- Show newly created approval in local state.
- Explain: approval does not grant direct cloud execution in MVP.

Columns:

- status
- policy reason
- cost impact
- security summary
- requester/agent
- capsule/artifact links

Acceptance:

- Approval UX не выглядит как разрешение на cloud apply.
- Copy uses review/governance/PR gate language.

#### Surface 7: Activity / Audit

Purpose: фильтруемый stream.

MVP filters:

- event type
- capsule id
- artifact id
- text search in summary

Event display:

- event type badge
- timestamp
- summary
- user/agent/workspace ids
- capsule/artifact links
- expandable JSON evidence

Acceptance:

- Audit stream readable, not raw unstructured dump.
- Tool calls, capsule creation, artifact generation are visible.

#### Surface 8: Billing

Purpose: minimal billing/restricted-mode visibility.

Display:

- current plan
- balance
- restricted mode badge
- low-balance threshold
- explanation of restricted behavior

Acceptance:

- If restricted mode is true, UI explains planning/tool call impact.
- Billing is visually separate from AWS cost estimates.

#### Surface 9: Policies

Purpose: policy visibility, not full management.

Display:

- active mode: `plan-only`
- blocked action classes:
  - direct apply
  - delete resource
  - mutating cloud operation
- hidden dangerous tools from active capsule
- reason codes and explanations

Acceptance:

- Governance logic is not hidden.
- User can navigate from policy visibility to capsule evidence.

## 5. Visual direction

Style: industrial control plane, high-density but readable.

Principles:

- Strict, technical, neutral.
- High scannability.
- Dense tables for governance data.
- Summary cards only where they reduce cognitive load.
- Badges with text and icon, not color-only meaning.
- Right-side evidence drawer for detail without losing context.

Design tokens:

- Background: dark graphite / slate.
- Surface: layered dark neutral cards.
- Accent blue: active scope and informational state.
- Amber: warning / needs review.
- Red: blocked / high risk.
- Green: healthy / allowed / completed.
- Gray: hidden / disabled / not configured.

Accessibility:

- WCAG AA contrast target.
- Keyboard navigation for nav, tabs, drawers, forms.
- Focus rings visible.
- Semantic tables for tabular data.
- ARIA only where native semantics are insufficient.

## 6. Frontend architecture

Suggested structure:

```text
frontend/
  package.json
  vite.config.ts
  tsconfig.json
  src/
    app/
      App.tsx
      router.tsx
      providers.tsx
    api/
      client.ts
      types.ts
      queries.ts
    features/
      assistant-run/
        AssistantRunPage.tsx
        SmartMcpAssistant.tsx
        tool-ui.tsx
      overview/
        OverviewPage.tsx
      catalog/
        CatalogPage.tsx
      capsules/
        CapsuleDetailPage.tsx
      artifacts/
        ArtifactDetailPage.tsx
      approvals/
        ApprovalsPage.tsx
      audit/
        AuditPage.tsx
      billing/
        BillingPage.tsx
      policies/
        PoliciesPage.tsx
    shared/
      components/
        AppShell.tsx
        ScopeBar.tsx
        StatusBadge.tsx
        EvidenceDrawer.tsx
        EmptyState.tsx
        DataTable.tsx
      design/
        tokens.css
        base.css
      utils/
        format.ts
        severity.ts
```

Dependency rules:

- `features/*` may import from `shared/*` and `api/*`.
- `shared/*` must not import from `features/*`.
- API DTO types live in `api/types.ts` and mirror backend response schemas.
- UI state for current run lives in a scoped provider or store, not global ad hoc props.

## 7. State and data strategy

Use TanStack Query for server state:

- health
- billing summary
- audit events
- capsule by id
- artifact by id
- tools list by capsule id

Use React local/scoped state for:

- current active run ids: `capsuleId`, `artifactId`
- last connected cloud account
- tool call results in current session
- UI drawer state
- active filters

No derived-state effects:

- Compute severity counts, cost badges, selected/hidden counts during render or via small pure helpers.

## 8. API integration plan

Implement typed API client:

- `connectAwsAccount(payload)` -> `POST /api/cloud-accounts/aws/connect`
- `createPlan(payload)` -> `POST /api/control-plane/plan`
- `listCapsuleTools(capsuleId)` -> `GET /mcp/tools/list/{capsule_id}`
- `callTool(capsuleId, payload)` -> `POST /mcp/tools/call/{capsule_id}`
- `getCapsule(capsuleId)` -> `GET /api/tool-capsules/{capsule_id}`
- `getArtifact(artifactId)` -> `GET /api/artifacts/{artifact_id}`
- `listAuditEvents()` -> `GET /api/audit-events`
- `getBillingSummary()` -> `GET /api/billing/summary`
- `createApproval(payload)` -> `POST /api/approvals`

Error contract handling:

- Map backend `detail.reasonCode` to user-facing messages.
- Highlight deterministic errors:
  - `hidden_tool`
  - `expired_capsule`
  - `insufficient_balance`
  - `policy_denied`
  - `tool_not_in_capsule`

## 9. Assistant-ui implementation plan

### 9.1. Initial setup

Install core packages:

- `@assistant-ui/react`
- assistant-ui generated thread component via `npx assistant-ui@latest add thread` or shadcn registry equivalent
- `@tanstack/react-query`
- `react-router-dom`
- `tailwindcss`
- test dependencies

### 9.2. Runtime approach

Implement a lightweight custom runtime adapter for MVP:

- User message submitted through assistant UI.
- Adapter calls `createPlan`.
- Adapter creates assistant message containing structured plan summary.
- Tool action cards call MCP endpoints explicitly.

If custom runtime requires more effort than justified for the first pass:

- Use assistant-ui Thread as visual/chat surface.
- Wrap backend plan execution with controlled input and message list.
- Keep public component boundaries ready for migration to full `AssistantRuntimeProvider`.

### 9.3. Tool UI components

Create tool renderers with `makeAssistantToolUI` where runtime supports it, or equivalent local cards initially:

- `ArchitectureToolUI`
- `AwsInventoryToolUI`
- `TerraformToolUI`
- `CostEstimateToolUI`
- `SecurityReviewToolUI`
- `ApprovalToolUI`

Each tool UI must show:

- arguments
- status
- summary
- evidence
- warnings
- audit event id

## 10. Implementation phases

### Phase 0: Frontend project bootstrap

Tasks:

- Create `frontend/` Vite React TypeScript app.
- Configure Tailwind and design tokens.
- Add assistant-ui dependencies and generated thread component.
- Add TanStack Query provider.
- Add router and AppShell.
- Add API base URL config: `VITE_SMART_MCP_API_BASE_URL`.

Acceptance:

- `npm run dev` starts frontend.
- `/health` can be queried from frontend.
- App shell renders nav and scope bar.

### Phase 1: API client and typed contracts

Tasks:

- Add DTO types matching backend schemas.
- Implement fetch client with typed methods.
- Add error normalization for backend reason codes.
- Add query hooks/mutations.

Acceptance:

- TypeScript catches invalid API response usage.
- Hidden/expired/insufficient-balance errors render deterministic UI messages.

### Phase 2: Assistant Run page

Tasks:

- Build Assistant Run page with assistant-ui thread surface.
- Add prompt examples.
- Add AWS connect card.
- Submit prompt to `POST /api/control-plane/plan`.
- Store active `capsuleId` and `artifactId`.
- Load `tools/list` for capsule.
- Add tool action cards and call selected tools.

Acceptance:

- User can complete full planning flow from UI.
- Dangerous tools are not exposed as buttons.
- Tool call output shows structured status/evidence/warnings.

### Phase 3: Tool Capsule and Artifact pages

Tasks:

- Implement Capsule Detail page.
- Implement Artifact Detail page with tabs.
- Add code block rendering for Terraform.
- Add security findings table.
- Add cost estimate panel.
- Add create approval CTA.

Acceptance:

- Capsule page clearly separates selected and hidden tools.
- Artifact page shows `No apply path` and `estimate_only` labels.
- Approval can be created from artifact context.

### Phase 4: Governance support pages

Tasks:

- Overview page.
- Audit page with filters.
- Billing page.
- Policies page.
- Minimal Catalog page.
- Approvals page with local/new approvals and governance copy.

Acceptance:

- Overview gives current workspace posture.
- Audit can be filtered by event type and searched.
- Billing separates Smart MCP balance from AWS cost estimate.
- Policies expose hidden/blocked reasons.

### Phase 5: Testing and quality gates

Tasks:

- Unit tests for pure formatters and severity mapping.
- Component tests for badges, capsule tables, artifact panels.
- Integration tests for Assistant Run page with mocked API.
- Playwright smoke test against local backend:
  - connect AWS account
  - create plan
  - list tools
  - call Terraform and Security tools
  - create approval
  - verify audit visibility
- Accessibility checks for keyboard navigation and labels.

Acceptance:

- `npm run typecheck` passes.
- `npm run test` passes.
- E2E smoke covers main flow.
- Manual keyboard pass for nav, prompt, tabs, dialogs/drawers.

### Phase 6: Documentation

Tasks:

- Update root README with frontend setup.
- Add `frontend/README.md`.
- Add UI implementation notes linked to backend endpoints.
- Document known backend limitations.

Acceptance:

- New developer can run backend and frontend locally.
- UI scope and deferred capabilities are explicit.

## 11. Required backend follow-ups discovered by UI planning

These are not required for first UI pass, but should be tracked:

- Add CORS middleware or documented same-origin proxy strategy.
- Add list endpoints:
  - `GET /api/cloud-accounts`
  - `GET /api/tool-capsules`
  - `GET /api/artifacts`
  - `GET /api/approvals`
- Add `GET /api/workspace/summary` for Overview cards.
- Add `GET /api/policies/effective` for policy visibility without relying on active capsule.
- Add OpenAPI-generated TypeScript client once backend contract stabilizes.
- Add persistence adapter before UI relies on reload survival.

## 12. Risks and mitigations

Risk: assistant-ui expects chat/streaming runtime, while backend currently exposes planning API only.

Mitigation: start with controlled assistant run surface and isolate runtime adapter behind `SmartMcpAssistant`.

Risk: UI appears richer than backend data quality.

Mitigation: label synthetic/scaffold data explicitly and avoid fake live cloud claims.

Risk: no list endpoints limits catalog/dashboard.

Mitigation: use active run state plus audit stream for MVP; plan backend list endpoints next.

Risk: governance hidden logic can become invisible in chat-only UX.

Mitigation: make Tool Capsule Detail and Policies first-class navigation items.

Risk: dark dense UI may hurt readability.

Mitigation: enforce token contrast, table density controls and keyboard/a11y checks.

## 13. Definition of Done

UI MVP is complete when:

- Frontend project starts locally with documented commands.
- User can connect AWS scaffold account from UI.
- User can submit planning prompt through assistant-oriented flow.
- UI displays returned Tool Capsule and Artifact.
- UI shows selected tools and hidden dangerous tools with reasons.
- User can call selected MCP tools and inspect structured outputs.
- User can create governance-only approval request.
- Audit, Billing and Policy pages render meaningful data from backend.
- Tests cover main flow and deterministic error rendering.
- Documentation states scope, limitations and next steps.

## 14. Suggested execution order for implementation

1. Bootstrap `frontend/` with Vite/React/TS/Tailwind/assistant-ui.
2. Add API client and DTO types.
3. Build AppShell, ScopeBar and design tokens.
4. Build Assistant Run page and full plan flow.
5. Build Capsule Detail and Artifact Detail.
6. Build Audit, Billing, Policies, Approvals and Overview pages.
7. Add tests and E2E smoke.
8. Update documentation.

## 15. Out of scope for this UI iteration

- Full role-specific dashboards for founder/platform/security/finops/developer.
- Real-time streaming assistant responses.
- Live AWS topology map.
- Persistent catalog across reloads without backend persistence.
- Advanced search across all entities.
- Recommendation lifecycle.
- Payment provider UI.
- Multicloud views.
- Policy management editor.
