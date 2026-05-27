# Реализованный vertical slice

Документ фиксирует, какой срез реализован в коде относительно `docs/Smart_MCP_User_Stories_Development_Plan_ru.md`, `docs/Smart_MCP_Cloud_Control_Plane_BRD.md`, `docs/Smart_MCP_Cloud_Control_Plane_PRD.md` и `docs/Smart_MCP_Cloud_Control_Plane_TRD.md`.

## Покрытый сценарий

`AWS read-only onboarding -> planning request -> intent classification -> policy-aware routing -> Tool Capsule -> MCP tools/list and tools/call -> plan-only artifact bundle -> audit trail -> approval-as-review state`

## Что реализовано

- Tenant foundation: `Organization`, `Workspace`, `User`, `Agent`.
- Cloud onboarding shell: `CloudAccount` with `connected_read_only` state.
- Tool Registry with safe and dangerous tools.
- Policy Engine with deny/hide semantics for dangerous tools.
- Smart Tool Router with max visible tool cap.
- Tool Capsule with TTL, selected tools, hidden tools and risk boundaries.
- Artifact generation for one MVP template family.
- Cost estimate contract with assumptions and budget comparison.
- Security findings contract with severity, evidence and action.
- Audit event stream for request, routing, capsule, artifact and tool call lifecycle.
- Billing guard skeleton and restricted-mode behavior.
- Approval request as governance state without direct cloud execution.

## Как это соотносится с требованиями

- BRD/PRD: соблюден `AWS-first`, `read-only`, `plan-only`, `review-first`, `no direct apply`.
- TRD: покрыты базовые Must-requirements для `MCP Gateway`, `Tool Registry`, `Intent Classification`, `Smart Tool Router`, `Tool Capsule`, `IaC`, `Cost`, `Security`, `Approval`, `Audit`, `Billing skeleton`.
- Development Plan: реализован первый минимальный вертикальный срез для Epic 1, 3, 4, 5, 6, 7 и частично 10/11.

## Что отложено

- Live AWS connector и real discovery.
- MongoDB/Atlas persistence adapter.
- Frontend/dashboard на `assistant-ui`.
- GitHub PR publication.
- Multi-cloud connectors.
- Advanced billing, ledger and payment webhooks.
- Recommendation lifecycle and role-aware dashboards.

## Почему выбран именно этот срез

Пустой репозиторий не позволял безопасно закрыть весь объем BRD/PRD/TRD за один проход. Реализованный срез дает проверяемую и расширяемую основу, покрывает основные safety и governance требования и не блокирует следующие этапы по roadmap.
