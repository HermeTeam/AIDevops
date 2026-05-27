# Основные пользовательские пути Smart MCP Cloud Control Plane

**Версия:** 0.1  
**Дата:** 27 мая 2026  
**Язык:** русский  
**Статус:** draft for product/design/engineering alignment  
**Основание:**
- `docs/Smart_MCP_Cloud_Control_Plane_BRD.md`
- `docs/Smart_MCP_Cloud_Control_Plane_PRD.md`
- `docs/Smart_MCP_Cloud_Control_Plane_TRD.md`
- `docs/Smart_MCP_UI_Best_Practices_Report_ru.md`

---

## 1. Формат user story

Документ использует формат **who-when-why**:

> **Как [кто], когда [ситуация/триггер], я хочу [действие/результат], чтобы [ценность/причина].**

Истории ниже описывают основные пользовательские пути для ключевых групп Smart MCP Cloud Control Plane. Они могут быть использованы как основа для journey maps, epics, acceptance criteria, UX flows и тестовых сценариев.

---

## 2. SoloFounders / CTO small teams

**Основная цель группы:** быстро и безопасно запустить cloud infrastructure без найма DevOps, сохранив контроль над cost, security и production-readiness.

### SF-01. Первый безопасный cloud plan

**Как technical founder или CTO small team, когда я впервые подключаю AWS account к Smart MCP, я хочу получить безопасный read-only / plan-only infrastructure plan, чтобы понять, как запустить продукт без прямого риска для облачной среды.**

### SF-02. Архитектура под бюджет

**Как technical founder или CTO small team, когда я описываю workload, например FastAPI + Postgres + Redis + S3, и указываю месячный бюджет, я хочу получить architecture recommendation, Terraform/OpenTofu draft и cost estimate, чтобы принять решение до расходов на инфраструктуру.**

### SF-03. Production-readiness review

**Как CTO small team, когда мой продукт приближается к production запуску, я хочу увидеть readiness summary по backup, monitoring, IAM, public exposure, rollback и cost risks, чтобы исправить критичные пробелы до запуска.**

### SF-04. Выбор между архитектурными вариантами

**Как technical founder, когда у меня есть несколько возможных cloud-архитектур, я хочу сравнить их по стоимости, сложности эксплуатации и security posture, чтобы выбрать вариант, соответствующий стадии продукта и бюджету.**

### SF-05. Понятный список next best actions

**Как founder или CTO, когда я открываю Overview dashboard, я хочу видеть 3–5 самых важных рекомендаций по cost, security и reliability, чтобы не тратить время на низкоприоритетный operational noise.**

### SF-06. Self-serve onboarding в IDE/agent workflow

**Как technical founder, когда я работаю в Claude Code, Cursor или VS Code, я хочу подключить Smart MCP через one-call onboarding, чтобы использовать безопасные cloud tools прямо из привычного coding workflow.**

### SF-07. Контроль расходов Smart MCP и cloud budget

**Как CTO small team, когда я использую платные Smart MCP функции и генерирую reports, я хочу видеть balance, forecast, usage breakdown и low-balance alerts, чтобы контролировать расходы продукта и не получить неожиданных блокировок.**

---

## 3. DevOps / Platform engineers

**Основная цель группы:** уменьшить ручную рутину, стандартизировать IaC, снизить риск AI-agent actions и дать разработчикам безопасный self-service.

### DP-01. Стандартизированный IaC blueprint

**Как DevOps или platform engineer, когда команда запрашивает новый сервис или окружение, я хочу получить стандартизированный Terraform/OpenTofu blueprint с security и cost checks, чтобы ускорить provisioning review без ручного написания всего с нуля.**

### DP-02. Контролируемый AI self-service для разработчиков

**Как platform engineer, когда разработчики хотят использовать AI agents для cloud задач, я хочу выдавать им только read-only или plan-only Tool Capsules, чтобы self-service не превращался в неконтролируемый доступ к инфраструктуре.**

### DP-03. Review сгенерированного IaC перед PR

**Как DevOps engineer, когда Smart MCP или агент генерирует IaC artifact, я хочу проверить validation result, security findings, cost estimate и diff summary, чтобы безопасно отправить изменения в GitHub PR.**

### DP-04. Tool Capsule investigation

**Как platform engineer, когда агент выполнил или попытался выполнить cloud workflow, я хочу открыть Tool Capsule detail и увидеть exposed tools, hidden tools, policy reasons и tool-call timeline, чтобы быстро понять поведение агента.**

### DP-05. Fleet-level visibility

**Как platform engineer, когда я управляю несколькими workspaces, accounts и environments, я хочу использовать глобальные scope filters и fleet overview, чтобы быстро находить проблемные сервисы, policy gaps и cost/security anomalies.**

### DP-06. Автоматизация повторяющихся рекомендаций

**Как platform engineer, когда я вижу повторяющиеся recommendations по cost, security или IaC quality, я хочу группировать их по owner, service и pattern, чтобы превратить частые ручные исправления в reusable templates или policies.**

### DP-07. Безопасная деградация при сбоях зависимостей

**Как DevOps engineer, когда policy engine, billing service, model provider или cloud API недоступны, я хочу, чтобы Smart MCP автоматически снижал scope до safe mode или блокировал рискованные действия, чтобы сбои платформы не приводили к опасным изменениям.**

---

## 4. Security engineers

**Основная цель группы:** контролировать доступ агентов, approvals, audit, IAM/network/security policies и предотвращать опасные cloud actions.

### SE-01. Effective access visibility

**Как security engineer, когда AI agents подключаются к cloud workflows, я хочу видеть effective access по users, agents, roles, Tool Capsules и policies, чтобы понимать фактическую поверхность доступа.**

### SE-02. Скрытие dangerous tools по умолчанию

**Как security engineer, когда создаётся новая workspace или session, я хочу, чтобы tools уровня apply, delete, iam.write, network.public_expose и secret.read были скрыты или заблокированы по умолчанию, чтобы снизить риск критичных инцидентов.**

### SE-03. Approval с доказательствами

**Как security engineer, когда действие требует approval, я хочу видеть requester, agent, diff/plan, cost impact, security findings, policy reason и approver chain, чтобы принимать решение на основании evidence, а не формальной галочки.**

### SE-04. Расследование blocked или risky action

**Как security engineer, когда действие агента было заблокировано или переведено в approval-required state, я хочу открыть audit trail с policy decision, reason code, capsule state и tool-call context, чтобы объяснить причину блокировки и проверить корректность политики.**

### SE-05. IAM и public exposure review

**Как security engineer, когда Smart MCP проверяет Terraform, cloud discovery или proposed architecture, я хочу получать severity-based findings по broad IAM, public S3, public load balancers и permissive security groups, чтобы устранять наиболее опасные misconfigurations до production.**

### SE-06. Policy drift monitoring

**Как security engineer, когда policies, roles или exceptions изменяются, я хочу видеть drift, recent changes, coverage и violations в Policy Monitor, чтобы не потерять контроль над governance model.**

### SE-07. Audit export readiness

**Как security или compliance engineer, когда мне нужно подготовить evidence для внутреннего контроля или enterprise review, я хочу экспортировать audit events с identity, timestamps, policy decisions и action summaries, чтобы подтвердить управляемость AI-agent cloud access.**

---

## 5. FinOps / CFO

**Основная цель группы:** снизить waste, видеть cost impact до изменений, контролировать budget, allocation, balance и forecast.

### FO-01. Pre-change cost impact

**Как FinOps specialist или CFO, когда команда планирует новую cloud architecture или IaC change, я хочу видеть estimated monthly cost, assumptions, high-cost components и budget comparison до merge или approval, чтобы предотвратить неожиданный рост расходов.**

### FO-02. Cost spike investigation

**Как FinOps specialist, когда AWS bill или forecast резко растёт, я хочу получить breakdown по workspace, service, cloud account, environment и cost drivers, чтобы найти источник роста и назначить owner.**

### FO-03. Waste recommendations inbox

**Как FinOps specialist, когда Smart MCP обнаруживает NAT Gateway traps, overprovisioned DB, idle resources, snapshots или data transfer risks, я хочу видеть recommendations с expected savings, owner, effort и status, чтобы управлять экономией как рабочим процессом.**

### FO-04. Budget and spending limits control

**Как CFO или finance-aware operator, когда usage приближается к budget или spending limit, я хочу получать alerts, forecast и restricted-mode explanation, чтобы заранее принять решение о top-up, лимитах или оптимизации.**

### FO-05. Allocation по owner и service

**Как FinOps stakeholder, когда я смотрю Cost & Value dashboard, я хочу видеть расходы по owners, services, workspaces, environments и agents, чтобы cost accountability была привязана к реальным командам и продуктам.**

### FO-06. Разделение cloud cost и Smart MCP billing

**Как CFO, когда я анализирую расходы, я хочу чётко отличать estimated cloud infrastructure cost от billing Smart MCP, balance charges и usage credits, чтобы не смешивать разные категории расходов.**

### FO-07. Billing ledger and exports

**Как finance stakeholder, когда мне нужны бухгалтерские данные, я хочу видеть ledger transactions, payment status, invoices/receipts metadata и export billing data, чтобы закрывать финансовую отчётность и разбирать refunds/chargebacks.**

---

## 6. Developers

**Основная цель группы:** получать безопасные cloud tools прямо из IDE/agent workflow и быстро понимать operational context своих сервисов.

### DEV-01. Безопасный cloud workflow из IDE

**Как developer, когда я работаю в Claude Code, Cursor или VS Code и хочу попросить агента помочь с cloud задачей, я хочу получить только разрешённые tools из active Tool Capsule, чтобы работать быстро без риска вызвать опасные cloud actions.**

### DEV-02. Понимание скрытых и заблокированных tools

**Как developer, когда агент не видит или не может вызвать cloud tool, я хочу получить понятное объяснение hidden/blocked reason, policy mode и approval requirement, чтобы понимать ограничения без обращения к platform team.**

### DEV-03. Service context page

**Как developer, когда я открываю страницу своего service или app, я хочу видеть owner, repo, docs, environment, latest agent sessions, generated artifacts, cost snapshot и security risks, чтобы быстро восстановить operational context.**

### DEV-04. IaC generation for feature delivery

**Как developer, когда моей feature нужен новый storage, queue, worker или API component, я хочу сгенерировать plan-only IaC proposal и PR-ready summary, чтобы передать platform review без ручного изучения всех cloud services.**

### DEV-05. Debugging agent workflow

**Как developer, когда AI-agent workflow завершился ошибкой или partial result, я хочу видеть execution timeline, tool calls, warnings, policy decisions и dependency failures, чтобы понять, что исправить в запросе, коде или конфигурации.**

### DEV-06. Security/cost feedback before PR merge

**Как developer, когда я готовлю инфраструктурный PR, я хочу получить automated security findings, cost estimate и remediation suggestions, чтобы исправить проблемы до review и ускорить merge.**

### DEV-07. Быстрый доступ к runbooks и artifacts

**Как developer, когда Smart MCP создаёт architecture decision, Terraform/OpenTofu output, cost report или security report, я хочу открыть эти artifacts из IDE, PR или service page, чтобы не искать контекст в разных инструментах.**

---

## 7. Сквозные выводы для дальнейшей детализации

1. **Tool Capsule является центральным UX и security объектом** для DevOps, Security и Developers.
2. **Overview, Recommendations, Audit, Billing и Policy Visibility** должны быть связаны через общие entities, owners и scope filters.
3. **Plan/review-first модель** должна быть явно отражена в пользовательских путях, чтобы не создавать ожидание direct cloud apply в MVP.
4. **Cost, security и policy explanations** должны появляться до выполнения рискованных действий, а не только постфактум.
5. **IDE/client workflow и dashboard workflow** должны использовать одну и ту же governance model, audit trail и policy semantics.
6. **Каждый user journey должен иметь testable counterpart**: routing test, policy test, UI acceptance test, audit completeness test или billing/restricted-mode test.
