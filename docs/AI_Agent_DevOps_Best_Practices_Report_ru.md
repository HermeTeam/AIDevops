# Глубокое исследование современных практик DevOps и AI-agent DevOps

**Дата:** 24 июня 2026  
**Проект:** Smart MCP Cloud Control Plane  
**Язык:** русский  
**Статус:** research report для product, architecture, DevOps/SRE, security и AI-agent runtime handoff

---

## 1. Короткий вывод

Современный DevOps в 2026 году уже нельзя сводить к CI/CD, Kubernetes и Terraform. Зрелые команды строят delivery-систему вокруг пяти вещей: небольшие изменения, автоматизированная проверка, надежные платформенные "golden paths", измеримая надежность и понятная ответственность за риски. AI-агенты ничего из этого не отменяют. Они скорее усиливают то, что уже есть.

Если платформа хорошая, агент ускоряет рутинные задачи: подготовить pull request, написать тесты, сгенерировать Terraform draft, собрать диагностику, объяснить сбой. Если платформа слабая, агент быстрее создает хаос: больше pull requests без контекста, больше flaky-тестов, больше секретов в логах, больше неподтвержденных действий в cloud.

Главный практический вывод для Smart MCP:

> AI-agent DevOps должен быть не "автономный робот с cloud admin access", а управляемый delivery worker: он работает через временный контекст, ограниченный набор инструментов, PR/plan-first workflow, policy gates, observability и audit trail.

Это хорошо совпадает с текущей идеей Smart MCP: dynamic Tool Capsule, deterministic policy, read-only/plan-only режим, explicit confirmation/approval для опасных действий и MCP-compatible доступ к инструментам.

---

## 2. Методология и источники

Исследование опирается на публичные материалы DORA, Google SRE, GitHub, OWASP, NIST, OpenGitOps, OpenTelemetry, SLSA и CISA. Я отбирал источники по двум критериям:

1. Они описывают практики, которые уже применимы в production delivery.
2. Они дают прямые последствия для AI-agent DevOps, а не только общие советы про AI.

Ключевые опорные источники:

- DORA 2024 и DORA 2025 по AI-assisted software development, platform engineering и delivery metrics [1][2][3][4].
- DORA capabilities по continuous delivery и test automation [5][6].
- Google SRE по SLO, SLIs и error budgets [7][8].
- OpenGitOps principles [9].
- OpenTelemetry observability primer [10].
- SLSA provenance и build isolation requirements [11].
- GitHub Copilot cloud agent docs и GitHub Actions security guidance [12][13][14].
- OWASP Top 10 for LLM Applications / GenAI Security Project [15].
- NIST AI RMF и Generative AI Profile [16].
- CISA Secure by Design guidance [17].
- MCP specification security principles [18].

---

## 3. Что изменилось в DevOps к 2026 году

### 3.1. AI ускоряет локальную работу, но не чинит delivery-систему

DORA 2024 фиксирует неприятный для многих команд факт: AI-инструменты повышают индивидуальную продуктивность, flow и удовлетворенность работой, но могут ухудшать стабильность и throughput доставки, если у команды слабые тесты, большие изменения, ручные review-процессы и нестабильные приоритеты [1].

DORA 2025 формулирует это еще жестче: AI adoption является усилителем. При высокой платформенной зрелости эффект AI на организационную производительность становится сильным и положительным. При низком качестве платформы эффект почти исчезает [3].

Практический смысл простой: внедрять AI-агентов до платформенной дисциплины опасно. Агент может быстрее писать код, но downstream bottlenecks остаются прежними: тесты, security review, deploy approval, flaky environments, отсутствующие runbooks.

### 3.2. Platform engineering стал обязательным слоем

DORA описывает internal developer platform как продукт для разработчиков, а не как набор инфраструктурных тикетов. В 2025 году 90% организаций в исследовании DORA уже используют internal developer platform, а 76% имеют выделенные platform teams [3].

Качественная платформа делает четыре вещи:

- снижает cognitive load;
- дает self-service "golden paths";
- возвращает понятный feedback о результате действий;
- стандартизирует безопасность, тестирование и deployment.

Для AI-агентов это особенно важно. Агенту нельзя давать "сырую" инфраструктуру с сотнями API. Ему нужен короткий безопасный путь: создать branch, построить plan, запустить тесты, получить cost/security summary, открыть PR или запросить approval.

### 3.3. GitOps стал нормой для управления состоянием

OpenGitOps формулирует четыре принципа: desired state должен быть declarative, versioned and immutable, pulled automatically и continuously reconciled [9]. В контексте AI-agent DevOps это снижает риск прямых действий агента в production.

Агент не должен "пойти и поменять кластер". Правильнее так:

1. Агент генерирует или меняет декларативный state в Git.
2. Pipeline проверяет изменения.
3. Policy engine решает, допустимо ли это.
4. GitOps controller применяет изменения через уже известный reconciliation loop.
5. Drift и статус видны в observability/audit.

### 3.4. Supply chain security стала частью delivery, а не отдельной проверкой

SLSA требует provenance для artifacts, а более высокие уровни требуют authentic/unforgeable provenance и изоляцию build environment [11]. GitHub Actions guidance рекомендует least-privilege tokens, OIDC вместо long-lived cloud secrets, pinning third-party actions to full commit SHA, осторожность с self-hosted runners и защиту workflow-файлов через CODEOWNERS [13].

AI-агенты добавляют новый риск: они могут менять workflow-файлы, Dockerfiles, IaC, package manifests и policy files. Значит, supply chain controls должны покрывать не только людей, но и agent-authored changes.

---

## 4. Базовые практики современного DevOps

### 4.1. Работать маленькими изменениями

DORA metrics показывают, что throughput и stability не являются долгосрочным trade-off: хорошие команды доставляют лучше и быстрее [4]. Самый практичный путь туда - уменьшать размер изменений.

Для AI-агентов это означает:

- task decomposition до PR размером, который человек реально может проверить;
- запрет на "сделай всю миграцию" как один агентный run;
- одна цель на branch;
- один artifact bundle на change: diff, тесты, риски, cost impact, rollback note.

Для Smart MCP это можно превратить в policy:

```text
if proposed_change.touch_count > threshold or risk_level >= L4:
    require_plan_split = true
    require_human_review = true
```

### 4.2. CI/CD строить как fast feedback loop

DORA continuous delivery описывает delivery как способность выпускать изменения быстро, безопасно и устойчиво, причем не обязательно автоматически в production [5]. Важный нюанс: continuous delivery не равно continuous deployment. Даже regulated teams могут иметь continuous delivery, если система всегда в deployable state.

Практики:

- trunk-based development или короткоживущие branches;
- canonical build на каждый change;
- automated unit, integration, acceptance, security and performance checks;
- deployment automation;
- environment protections;
- rollback/roll-forward runbooks;
- clear deployment history.

Для AI-агентов:

- агент может создать PR, но не должен обходить CI;
- агент может исправлять failing tests, но каждое исправление должно быть в visible commit;
- агент не должен approve собственный PR;
- agent-generated code должен проходить те же gates, что human-generated code.

### 4.3. Тесты держать быстрыми и надежными

DORA test automation подчеркивает: тесты должны давать feedback меньше чем за 10 минут на локальной машине и в CI; flaky tests нельзя терпеть; acceptance tests должны покрывать реальные user journeys, а не просто повторять acceptance criteria [6].

Для AI-agent DevOps это критично. Если тесты flaky, агент начнет тратить токены и минуты на бессмысленное "исправление" случайных провалов. Если тесты медленные, агентные сессии будут упираться в лимиты времени и стоимости.

Рекомендуемый минимум:

| Уровень | Цель | Agent-specific правило |
|---|---|---|
| Unit | Быстро ловить ошибки логики | Агент обязан запускать affected unit tests перед PR |
| Integration | Проверять контракты между сервисами | Агент может запускать только sandboxed dependencies |
| E2E / acceptance | Проверять реальные user journeys | Агент не меняет snapshots без объяснения |
| Security scans | Проверять dependencies, secrets, IaC, SAST | Findings становятся частью PR summary |
| Policy tests | Проверять governance и cloud rules | Mutating IaC не проходит без policy pass |

### 4.4. Использовать GitHub Actions / CI runners как изолированный execution boundary

GitHub Copilot cloud agent работает в ephemeral development environment на базе GitHub Actions, может исследовать код, менять branch, запускать тесты и линтеры [12]. Это хороший паттерн для DevOps-агентов: агент действует не на машине разработчика и не в production, а в ограниченной среде.

Но GitHub docs также показывают ограничения:

- firewall снижает риск exfiltration, но не является полной защитой;
- firewall не применяется к MCP servers и setup steps;
- self-hosted runners могут быть persistently compromised;
- long-lived secrets в CI опасны;
- privileged triggers вроде `pull_request_target` требуют осторожности [13][14].

Практика для agent DevOps:

- ephemeral runner by default;
- no long-lived cloud credentials;
- OIDC short-lived credentials;
- network egress allowlist;
- no production network access from agent runner;
- no secrets until environment approval;
- audit logs for commands, tool calls, network blocks and artifact outputs.

### 4.5. Применять policy-as-code до deploy, а не после incident

Policy gates должны проверять:

- кто инициировал change;
- какой агент участвовал;
- какие файлы затронуты;
- какой environment;
- есть ли secret exposure;
- меняется ли IAM, network, billing, production database;
- какие cost/security findings появились;
- кто должен approve.

Для Smart MCP это уже почти готовая модель: `ToolCapsule`, `PolicyEngine`, `risk_level`, `hidden_tools`, `approval_required`, audit events.

---

## 5. AI-agent DevOps: зрелая модель вместо "автономного DevOps-бота"

### 5.1. Уровни автономии

Полезно разделять AI-agent DevOps на уровни. Это снижает путаницу в product copy, архитектуре и security review.

| Уровень | Что делает агент | Где допустимо |
|---|---|---|
| L0: explain | Объясняет систему, пишет runbook, отвечает на вопросы | Почти везде |
| L1: observe | Читает logs, metrics, traces, cloud inventory | Read-only sandboxes и prod read-only |
| L2: plan | Генерирует ADR, Terraform draft, cost/security report | Dev/staging/prod planning |
| L3: propose | Создает branch/PR, обновляет docs/tests/IaC | Через CI и review |
| L4: assist execution | Запускает approved workflow или deploy в staging | Только с policy + approval |
| L5: autonomous mutate | Сам меняет production/cloud state | Не рекомендовано для MVP и большинства enterprise cases |

Лучшая практика сейчас - L0-L3 по умолчанию, L4 только для ограниченных repeatable workflows, L5 почти всегда оставлять за пределами продукта или закрывать сильными controls.

### 5.2. Агент должен работать через PR/plan-first loop

GitHub Copilot cloud agent показывает рабочий pattern: агент исследует repo, строит план, делает изменения на branch, позволяет человеку review/iterate, затем создается PR [12]. Это гораздо безопаснее, чем агент, который напрямую применяет изменения.

Для cloud/IaC:

```text
prompt -> context collection -> Tool Capsule -> plan -> generated IaC -> tests/scans -> PR -> human review -> controlled deploy
```

Важный момент: plan и PR должны быть не "побочным артефактом", а основным интерфейсом контроля.

### 5.3. Tool access должен быть динамическим и минимальным

MCP specification прямо говорит, что tools are arbitrary code execution and must be treated with caution; hosts should obtain explicit user consent before invoking tools [18]. Для DevOps это особенно остро: один tool может создать public bucket, изменить IAM или удалить ресурс.

Правильный подход:

- агент не видит полный tool registry;
- tools выбираются под текущий intent;
- dangerous tools скрыты или gated;
- tool descriptions считаются недоверенными, если server не trusted;
- перед execution идет call-time policy evaluation;
- каждый tool call пишет audit event.

Это ровно та область, где Smart MCP может быть сильнее обычного MCP server.

### 5.4. Агенту нужен контекст, но не весь контекст

AI-агентам полезны:

- repo instructions;
- architecture docs;
- service catalog;
- active incident context;
- latest deployment history;
- SLO status;
- policy mode;
- cloud account/environment scope;
- cost budget;
- allowed tools;
- known constraints.

Но им не нужны:

- plaintext secrets;
- полный cloud dump;
- все MCP tools;
- все audit logs;
- unrestricted production credentials;
- internal notes без redaction.

Практика: context budget + redaction + retrieval by need + audit of what was shown.

### 5.5. Agent identity должна быть first-class

В DevOps обычно логируют user, service account и CI job. Для AI-agent DevOps этого мало. Нужны поля:

- agent_id;
- model/provider;
- tool capsule id;
- prompt/task id;
- session id;
- branch/PR id;
- human requester;
- approver;
- policy decision;
- token/cost usage;
- tool call trace.

Без этого невозможно отвечать на базовые вопросы: кто попросил агента, что он видел, какие tools были доступны, почему action разрешили или заблокировали, какой PR/деплой родился из этой сессии.

---

## 6. Security для AI-agent DevOps

### 6.1. Основные угрозы

OWASP LLM Top 10 выделяет риски prompt injection, insecure output handling, sensitive information disclosure, insecure plugin design, excessive agency, overreliance и supply chain vulnerabilities [15]. Для DevOps эти риски становятся практическими:

| Риск OWASP | DevOps пример |
|---|---|
| Prompt injection | Issue/README/log заставляет агента игнорировать policy и exfiltrate secrets |
| Insecure output handling | Агент генерирует shell/YAML, который исполняется без validation |
| Sensitive information disclosure | Агент пересылает env, logs или Terraform state во внешний tool |
| Insecure plugin/tool design | MCP tool не проверяет auth или input schema |
| Excessive agency | Агент получает apply/delete/IAM write без gates |
| Overreliance | Команда merge-ит agent PR без review, потому что "тесты зеленые" |
| Supply chain | Агент обновляет dependency/action на вредоносную версию |

### 6.2. Prompt injection в DevOps особенно опасен

В обычном чат-боте prompt injection может испортить ответ. В DevOps-агенте prompt injection может поменять инфраструктуру. Поэтому любой контент из repo, issue, PR, logs, docs, artifacts и внешних MCP servers должен считаться untrusted input.

Практики:

- system/developer instructions не хранятся рядом с пользовательским контентом без clear precedence;
- агент не может сам повышать права;
- tool output не исполняется автоматически;
- generated commands проходят allowlist;
- dangerous arguments требуют confirmation;
- инструкции из logs/docs не могут менять policy.

### 6.3. Принцип least privilege для агентов

GitHub Actions security guidance рекомендует минимальные permissions для `GITHUB_TOKEN`, OIDC вместо long-lived cloud secrets, required reviewers для environment secrets и регулярный аудит секретов [13]. Для AI-агентов это надо усилить:

- agent token не равен human admin token;
- read-only cloud role по умолчанию;
- plan-only IaC role;
- no production secrets in agent runtime;
- environment secrets unlock only after protected environment approval;
- separate roles for code edit, test run, cloud read, deployment request;
- короткий TTL для session credentials.

### 6.4. Network egress должен быть управляемым

GitHub Copilot cloud agent firewall ограничивает internet access, чтобы снизить exfiltration risk, но GitHub прямо пишет, что firewall имеет ограничения и не покрывает MCP servers или setup steps [14].

Для Smart MCP и похожих систем:

- default-deny egress для agent runtimes;
- allowlist package registries и internal artifact stores;
- separate egress policy для MCP servers;
- logging of blocked destinations;
- no arbitrary webhook calls from agent;
- explicit approval для adding new external destination;
- DNS logging для расследований.

### 6.5. Secure-by-design вместо "прикрутим безопасность потом"

CISA Secure by Design рекомендует производителям брать ownership за security outcomes, быть прозрачными и вести security сверху, а не перекладывать риск на клиентов [17]. Для AI-agent DevOps это означает, что продукт должен блокировать опасные defaults сам.

Плохой default:

```text
Agent can call any cloud tool. Admin can restrict later.
```

Хороший default:

```text
Agent can only read and plan. Mutating tools are hidden or gated. Production changes require scoped approval and audit.
```

---

## 7. Observability для DevOps-агентов

### 7.1. Наблюдаемость должна покрывать agent runtime, не только приложение

OpenTelemetry определяет observability как возможность задавать вопросы о системе по telemetry signals: traces, metrics и logs [10]. Для AI-agent DevOps нужны дополнительные сигналы:

- prompt/session trace;
- tool selection trace;
- tool call spans;
- LLM model usage;
- policy decision spans;
- cost/security scan spans;
- approval wait time;
- PR lifecycle metrics;
- blocked operations;
- human override events.

Нужна сквозная трасса:

```text
User prompt
  -> intent classification
  -> tool capsule creation
  -> tool call(s)
  -> artifact generation
  -> policy/security/cost checks
  -> PR/deploy request
  -> approval
  -> deployment status
  -> SLO impact
```

### 7.2. Метрики для AI-agent DevOps

DORA metrics остаются базой: change lead time, deployment frequency, failed deployment recovery time, change fail rate, deployment rework rate [4]. Но для AI-агентов нужны дополнительные operational metrics.

| Категория | Метрики |
|---|---|
| Agent productivity | PRs created, PRs merged, median time to merge, agent task completion rate |
| Quality | human change rate after agent PR, test failure rate, rollback rate for agent-authored changes |
| Safety | blocked tool calls, risky tool requests, prompt injection detections, secret exposure attempts |
| Governance | approval wait time, approval rejection rate, policy false positives/negatives |
| Cost | tokens per successful task, CI minutes per agent run, cloud cost delta of proposed changes |
| Reliability | SLO impact after agent-authored deploys, incidents linked to agent changes |
| Platform | Tool Capsule reuse/rebuild rate, context size, tool selection precision |

### 7.3. SLO и error budgets должны управлять pace, включая AI changes

Google SRE рекомендует выбирать SLIs из того, что важно пользователям, задавать SLO и использовать error budget как механизм баланса между надежностью и изменениями [7][8].

Для AI-agent DevOps можно добавить policy:

```text
If service burns > 50% monthly error budget:
    agent-authored production changes require senior human approval
If service exceeds error budget:
    allow only P0/security/reliability fixes
    block feature deploys generated by agents
```

Это не наказание для команды. Это способ не ускорять изменения, когда система уже нестабильна.

---

## 8. Практики для CI/CD с AI-агентами

### 8.1. Branch и PR как обязательная граница

Агентные изменения должны идти через branch. Исключения возможны только для read-only diagnostics.

Рекомендуемый PR template для agent-authored changes:

```markdown
## Agent task
- Requester:
- Agent/session:
- Model:
- Tool Capsule:

## What changed
- Files changed:
- Generated artifacts:

## Validation
- Tests run:
- Linters:
- Security scans:
- IaC validation:

## Risk and rollback
- Risk level:
- Affected services/environments:
- Rollback plan:

## Policy
- Policy decision:
- Approval required:
- Audit event:
```

### 8.2. Защищать workflow-файлы сильнее, чем обычный код

AI-агент, который может менять `.github/workflows/*`, может менять delivery boundary. Поэтому:

- CODEOWNERS для workflow/IaC/security policy paths;
- required review from platform/security team;
- dependency review on workflow changes;
- pin actions to full SHA for high-risk workflows;
- disallow agent self-approval;
- separate CI workflows for untrusted PRs vs privileged deployments.

### 8.3. Environment protections и concurrency

GitHub Actions environments позволяют required reviewers, branch restrictions, protection rules и environment secrets; concurrency предотвращает несколько одновременных deploys в один environment [14].

Практики:

- one deployment in progress per production environment;
- required reviewers for production;
- wait timers for sensitive releases;
- custom deployment protection rules for SLO, security scan, change window and incident status;
- secrets visible only after environment approval;
- `deployment: false` for jobs that need environment config but should not create deployment history.

### 8.4. Agent hooks должны быть validation hooks, а не privilege escalation

GitHub Copilot cloud agent supports hooks, custom instructions, MCP servers and skills [12]. Для DevOps-агентов hooks полезны, если они запускают проверки:

- format/lint/test;
- SAST/SCA/IaC scan;
- policy validation;
- dependency diff;
- SBOM/provenance generation;
- PR summary generation.

Hooks не должны:

- выдавать агенту secrets;
- обходить branch protection;
- делать deploy без GitHub environment approval;
- вызывать external endpoints без egress policy.

---

## 9. Практики IaC и cloud operations

### 9.1. Plan-only по умолчанию

Для AI-agent DevOps лучший default - `terraform plan`, `opentofu plan`, `pulumi preview`, cloud read-only discovery. Direct apply должен быть редким workflow с отдельным approval path.

Для Smart MCP:

- `planning.generate_architecture` allowed;
- `iac.generate_terraform` allowed;
- `cost.estimate_monthly` allowed;
- `security.review_plan` allowed;
- `terraform.apply`, `delete_resource`, `iam.write` hidden/blocked или gated;
- L4/L5 actions require approval + confirmation.

### 9.2. Policy checks должны быть provider-aware

AI-агент может предложить ресурсы в AWS, DigitalOcean, Azure или GCP. Правила должны учитывать provider:

- public exposure;
- IAM/broad permissions;
- network ingress;
- managed database backups;
- encryption at rest;
- secrets handling;
- budget/cost traps;
- region/data residency;
- deletion protection.

В Smart MCP это лучше реализовывать через provider profiles и normalized risk metadata, а не через AWS-specific if-statements.

### 9.3. Cost guardrails до apply

AI-агент легко может выбрать дорогую архитектуру. Cost guardrails должны срабатывать до merge/deploy:

- budget extracted from prompt or workspace policy;
- monthly estimate range;
- line-item assumptions;
- high-cost components;
- budget delta vs current;
- approval if cost impact > threshold;
- block if no budget context for production infra.

### 9.4. Drift detection и reconciliation

GitOps controllers continuously reconcile desired state [9]. Но AI-agent DevOps требует отдельной видимости:

- кто изменил desired state;
- какой agent session создал change;
- почему actual state отличается;
- было ли manual console change;
- может ли агент предложить PR to reconcile drift;
- какие drift fixes safe, а какие требуют review.

---

## 10. AgentOps как новая часть DevOps

AgentOps - это operational discipline для AI-агентов. Она не заменяет DevOps/SRE, а добавляет слой управления агентами.

### 10.1. Что надо логировать

Минимальная запись по каждому agent run:

```yaml
agent_run:
  id: ...
  requester_user_id: ...
  agent_id: ...
  model: ...
  workspace: ...
  repo: ...
  environment_scope: ...
  prompt_summary: ...
  context_sources: [...]
  tool_capsule_id: ...
  selected_tools: [...]
  hidden_tools: [...]
  tool_calls: [...]
  policy_decisions: [...]
  artifacts: [...]
  pr_url: ...
  approvals: [...]
  cost:
    llm_tokens: ...
    ci_minutes: ...
    estimated_cloud_delta: ...
  outcome: success|partial|blocked|failed
```

### 10.2. Как оценивать качество агента

Нельзя оценивать агента только по количеству созданных PR. Нужен balanced scorecard:

- полезные PR merged / total PR created;
- доля PR, требующих серьезной человеческой переработки;
- test pass rate после первого agent attempt;
- security findings introduced vs fixed;
- incidents linked to agent changes;
- cost of agent runs;
- developer satisfaction;
- time saved на repeated tasks;
- policy violation attempts.

### 10.3. Agent feedback loop

После каждого significant run нужно сохранять:

- что сработало;
- что заблокировала policy;
- какие instructions были неполными;
- какие tools missing;
- какие tests flaky;
- какие docs устарели;
- какие permissions слишком широкие или слишком узкие.

Но memory должна быть scoped и reviewable. Агент не должен сам бесконтрольно накапливать operational secrets или постоянные правила.

---

## 11. Расширение: восемь Ops-доменов вокруг AI-agent DevOps

Базовый DevOps-слой уже недостаточен для production-систем, где AI-агенты участвуют в planning, review, release и operational workflows. На практике Smart MCP нужно проектировать не только под "чистый DevOps", но и под восемь смежных доменов. У каждого свой объект управления, свои guardrails и свои ошибки.

| Домен | Что реально управляем | Самая безопасная роль AI-агента | Жесткая граница |
|---|---|---|---|
| DevSecOps | SSDLC, supply chain, scans, secrets | propose/review | merge/deploy gates |
| CloudOps | accounts, environments, IaC, scaling | plan/review | apply/infra mutation |
| SecOps | detections, incidents, response | triage/enrich | destructive response |
| NetOps | connectivity, LB, ingress/egress, routes | validate/propose | public exposure / route change |
| BizDevOps / BizOps | связь delivery с KPI бизнеса | analyze/recommend | revenue-impacting action |
| LiveOps | live config, rollout, experiments | detect/propose | production flag/model change |
| PlatOps | internal platform, golden paths, self-service | orchestrate/self-service assist | capability escalation |
| TechOps | internal IT, endpoints, support, troubleshooting | diagnose/propose | admin remediation |

### 11.1. DevSecOps

В 2026 году DevSecOps - это уже не просто `SAST` в CI. Это полный `SSDLC`, где security requirements, provenance, secrets discipline и policy checks живут в том же delivery path, что и код, IaC, workflows и agent tooling [19][20].

Практики, которые стоит считать baseline:

1. Закладывать security requirements, abuse cases и threat modeling в backlog и PRD, а не вспоминать о них перед release.
2. Защищать security-sensitive paths через PR-first process: `.github/workflows`, IaC, auth config, policy files, provider registry и agent runtime config должны иметь усиленный review.
3. На каждом PR гонять минимум `SAST + SCA + secrets scanning + IaC scanning + container scanning`; `DAST` и API/browser security tests запускать на preview/staging artifacts.
4. Генерировать `SBOM` и provenance не только для приложений, но и для agent-adjacent artifacts: MCP servers, plugins, build steps, model adapters и контейнеров [11][19].
5. Убирать long-lived secrets из CI и agent paths: `OIDC`, workload identity, vault-backed secrets, environment approvals и short-lived credentials по умолчанию.
6. Пиновать mutable dependencies на immutable refs: GitHub Actions по full SHA, base images по digest, packages через lockfiles, external tools по version/hash policy [13].
7. Разделять trusted и untrusted execution paths: внешние PR, agent-authored changes и privileged workflows не должны делить один и тот же execution boundary.
8. Делать release evidence обязательным deliverable: scans, tests, cost delta, rollback note, security findings, provenance, approval trace.

Что меняется с AI-агентами:

- Agent-authored changes почти всегда нужно считать high-attention changes: они часто затрагивают workflow boundary, IaC и policy.
- Prompt, retrieved docs, tool descriptions и tool outputs становятся новыми untrusted inputs. Это уже часть SSDLC, а не отдельная AI-тема [15][21].
- Нужно проверять не только code artifacts, но и поведение агента: tool selection, prompt-injection resistance, secret handling, approval path.

Что это означает для Smart MCP:

- `Tool Capsule` должен быть не convenience-слоем, а security boundary с risk metadata, TTL и scope.
- Security-sensitive tools и файлы должны автоматически переводить run в более строгий review/approval path.
- Хороший output Smart MCP для DevSecOps - это не просто plan, а `artifact bundle`: plan, scan summary, provenance, cost/security review, rollback note и audit trace.

Антипаттерны:

- Давать агенту полный cloud/tool surface и надеяться, что prompt его "сдержит".
- Считать green CI достаточным review для workflow/IaC/IAM changes.
- Хранить cloud keys и PAT в agent runtime как постоянные credentials.

### 11.2. CloudOps

CloudOps в 2026 году - это provider-aware эксплуатация облака как кода: аккаунты, среды, quotas, scaling, DR, cost и drift управляются через declarative state, policy gates и безопасную automation [9][22][23].

Практики baseline:

1. Разделять trust zones по средам и риску: отдельные prod/non-prod scopes, отдельные сервисные идентичности, отдельные budgets и quotas.
2. Держать инфраструктуру в `IaC` и Git, а не в console memory: `Terraform`/`OpenTofu`, module standards, `fmt/validate/tests`, drift detection.
3. Делать `GitOps` или хотя бы PR-first нормой: change начинается с diff и plan, а не с ручного клика [9].
4. Выдавать разные credential classes на `read-only`, `plan-only`, `apply-with-approval`.
5. Настраивать autoscaling по SLO-сигналам, а не только по CPU: latency, request rate, queue depth, health checks, warmup/cooldown.
6. Проверять quotas, headroom и budget до rollout, а не после инцидента с превышением лимитов.
7. Делать `RTO/RPO`-driven DR: backup policy, restore drills, failover rehearsal, deletion protection.
8. Использовать provider-aware baselines для AWS и Яндекс.Облака: private networking by default, managed backups, encryption, load balancer health checks, zone-aware placement [24][25].
9. Строить golden paths для типовых workloads: web app, API, batch, AI backend, media pipeline.

Что меняется с AI-агентами:

- Агенту нужен не весь cloud API, а narrow operational path: observe -> plan -> review -> propose.
- `No silent fallback` становится обязательным правилом: если запрос про Яндекс.Облако, система не должна молча строить AWS-подобный plan.
- Cloud cost становится двухслойным: стоимость предлагаемых ресурсов и стоимость самого agent run.

Что это означает для Smart MCP:

- Нужны provider profiles и capability maps для AWS, Яндекс.Облака и других провайдеров.
- В `artifact bundle` CloudOps-path должен включать quota check, cost delta, DR note и rollback note.
- `plan-only` должен оставаться дефолтом; `apply` - отдельный governance workflow.

Антипаттерны:

- Разрешать `chat-to-apply` в production.
- Держать shared admin credentials для всех provider actions.
- Считать DR закрытым только потому, что "бэкап настроен".

### 11.3. SecOps

SecOps в 2026 году строится вокруг continuous detection, prioritization, investigation и response across identity, cloud, endpoint, runtime и agent layers. Это уже не просто SOC с SIEM, а operational security loop с нормализованной telemetry и human-controlled automation [16][29][30].

Практики baseline:

1. Централизовать telemetry: auth events, cloud audit, DNS, network logs, CI/CD events, runtime findings, app logs и traces.
2. Делать vulnerability prioritization risk-based: criticality, reachability, KEV/exploitation status, business impact и compensating controls.
3. Использовать SOAR для enrichment и low-risk response, но не для безусловного destructive execution.
4. Считать identity security first-class SecOps domain: MFA, JIT admin, scoped tokens, separation of duties.
5. Поддерживать runtime detection на host/container/Kubernetes/cloud слоях.
6. Держать IR playbooks на credential theft, secret leakage, supply-chain compromise, unauthorized cloud change и data exfiltration.
7. Хранить evidence и decision metadata так, чтобы расследование отвечало на вопрос "кто, что, почему и с каким scope сделал".

Что меняется с AI-агентами:

- Нужно мониторить не только users и service accounts, но и `agent_id`, `model/provider`, `session_id`, `tool_capsule_id`, `tool_name`, `approval_id`.
- Появляются новые attack classes: prompt injection, tool abuse, memory poisoning, approval manipulation, denial-of-wallet.
- Нужны kill switch и forced session termination как отдельные controls.

Что это означает для Smart MCP:

- Smart MCP должен эмитить сквозные traces и security logs на intent classification, capsule build, tool call, policy decision, approval и execution result.
- Детекции стоит строить на `hidden-tool bypass`, anomalous tool frequency, suspicious egress, privilege escalation attempts.
- MCP servers и tool adapters нужно считать отдельными trust domains.

Антипаттерны:

- Смешивать assistive AI и enforcement plane в один неаудируемый контур.
- Не логировать tool selection и approval state, а потом пытаться расследовать incident.
- Разрешать автоматический prod response без scoped approval.

### 11.4. NetOps

NetOps сегодня - это не "сетевик и CLI", а сеть как код и как intent: ingress, egress, routes, LB, segmentation, DNS и policy управляются declaratively и проверяются до исполнения [18][26][27][28].

Практики baseline:

1. Хранить `VPC/VNet`, subnets, routes, security groups/ACL, peering, gateways, LB и DNS в versioned IaC.
2. Разделять layers `intent -> policy -> implementation`, чтобы change сначала описывался как outcome, а потом переводился в provider primitives.
3. Использовать model-driven ops там, где это возможно: `OpenConfig`, `YANG`, typed schemas вместо свободного CLI.
4. Строить zero-trust segmentation: минимум доверия по сети, максимум policy по identity/role/workload.
5. Считать load balancing частью NetOps, а не только AppOps: health checks, weighted rollout, path/host rules, zone-awareness.
6. Делать continuous network validation: reachability analysis, exposure diff, DNS/TLS checks, SG/ACL drift checks.
7. Держать flow logs и streaming telemetry как default, а не как опцию для редких расследований.
8. Жестко управлять egress: allowlist external destinations, approvals на new public exposure и route changes.

Что меняется с AI-агентами:

- Агент должен работать через typed network intents, а не через free-form SSH/CLI.
- Перед любым network change нужен validation bundle: affected CIDRs, blast radius, public exposure before/after, rollback note.
- Tool descriptions и schemas для сетевых действий нельзя безусловно считать trusted.

Что это означает для Smart MCP:

- Нужны отдельные network capsules: `network.observe`, `network.plan`, `network.validate`, `network.change`.
- Free-form SSH/CLI mutation tools стоит блокировать по умолчанию.
- Для public exposure, broader CIDR, route table change, peering и TLS termination нужны отдельные approval classes.

Антипаттерны:

- Доверять одному prompt для dangerous network changes.
- Жить на static IP assumptions в autoscaled среде.
- Не иметь rollback path и post-change validation.

### 11.5. BizDevOps / BizOps

BizDevOps - это дисциплина, которая заставляет delivery и operations отвечать не только за скорость, но и за бизнес-результат. Иначе DevOps легко превращается в локальную оптимизацию без влияния на revenue, retention или conversion [1][2][4].

Практики baseline:

1. Мерить DORA-метрики на уровне сервиса/продукта, а не усреднять их по всей организации.
2. Связывать DORA с business KPI: conversion, churn, revenue per user, cost-to-serve, support load.
3. Поддерживать small batch size, чтобы change attribution, canary и rollback оставались управляемыми.
4. Разводить release control и experimentation: feature flag не заменяет эксперимент, а эксперимент не заменяет operational gate.
5. Проверять instrumentation через `A/A` и держать контрольные группы для значимых изменений.
6. Использовать `error budget` как бизнес-ограничение на pace изменений, а не как чисто SRE-метрику [7][8].
7. Реинвестировать capacity, высвобожденную AI, в качество платформы, тесты и observability, а не только в рост количества изменений.
8. Строить decision loop `hypothesis -> change -> rollout -> KPI/SLO delta -> scale/rollback`.

Что меняется с AI-агентами:

- Нужно оценивать не только финальный output агента, но и его trajectory: plan quality, tool choice, approvals, rollback correctness.
- Provider/model routing становится бизнес-переменной, потому что меняет cost, latency и иногда качество пользовательского опыта.
- Human approval для revenue-critical изменений - это часть business control, а не "недостаток автоматизации".

Что это означает для Smart MCP:

- Стоит связывать audit trail с outcome: какой run привел к какому rollout, SLO impact и business delta.
- High-impact changes можно раскладывать по policy tiers: read-only -> plan-only -> simulate -> limited rollout -> approved execute.
- Для Smart MCP полезны отдельные objects для experiments, rollout phases и outcome review.

Антипаттерны:

- Оптимизировать только engineering activity, игнорируя stability и revenue impact.
- Делать A/B без контрольной группы и без изоляции экспериментов.
- Считать approval тормозом, хотя он удерживает revenue-critical risk.

### 11.6. LiveOps

LiveOps - это поддержка и развитие уже работающего сервиса в реальном времени: flags, remote config, phased rollouts, experiments, incident actions, offer/content changes и быстрая обратная связь по живому трафику [32][33][34].

Практики baseline:

1. Управлять живым поведением через remote config и flags, а не делать redeploy по любой мелкой причине.
2. Для чувствительных правил держать server-authoritative logic: routing, pricing, eligibility, limits, security-sensitive toggles.
3. Инструментировать каждый live-change на conversion, retention, crash-free rate, latency, support volume и cost.
4. Для live code/data changes использовать zero-downtime rollout: blue-green, phased canary, pre/post verification, fast rollback.
5. Держать kill switch на каждую значимую live-функцию, experiment, model route и agent policy.
6. Любой временный live-object должен иметь owner, schedule, expiry и cleanup path.
7. Не смешивать growth experiments и incident mitigation в один operational поток.
8. Соединять quantitative telemetry и qualitative feedback: support, community, complaints, incident notes.

Что меняется с AI-агентами:

- LiveOps становится proactive loop: detect -> enrich -> propose -> approve -> execute -> evaluate.
- Даже смена provider/model/tool-capsule policy - это live change, потому что она влияет на UX, cost и risk.
- Агентам нужен prod context, но mutation rights должны быть уже, чем observability rights.

Что это означает для Smart MCP:

- Smart MCP логично рассматривать как LiveOps control plane для поведения AI-агентов.
- Для изменений model/provider route, approval policy и dangerous tool exposure стоит использовать phased rollout и control groups.
- На каждое live-изменение нужны expiry, owner, kill switch и outcome metrics.

Антипаттерны:

- Использовать remote config как скрытый backdoor в обход release governance.
- Делать автотюнинг по одной локальной метрике в ущерб LTV, trust или reliability.
- Не иметь мгновенного rollback для config/model-route изменений.

### 11.7. Platform Operations / PlatOps

PlatOps в 2026 году - это эксплуатация внутренней платформы как продукта для разработчиков и агентов: self-service слой над infra, delivery, observability, security и policy, который снижает cognitive load и ускоряет поставку изменений [3][35][36][37][38].

Практики baseline:

1. Относиться к платформе как к продукту: roadmap, adoption metrics, feedback loops, PM-функция.
2. Делать `self-service` реальным: новый сервис, environment или artifact path должен проходить через portal/API/CLI без ручного ticket-hand-off.
3. Доставлять golden paths в сборке: шаблоны, scaffolding, CI/CD, observability defaults, security defaults, owner metadata, rollback basics.
4. Вести software/service catalog как operational source of truth: owner, repo, dependencies, runtime, docs, runbooks, SLO, allowed capabilities.
5. Использовать scorecards для инженерного здоровья, а не для vanity-compliance: owner, alerts, runbook, SBOM, secrets posture, backup/DR, cost visibility.
6. Встраивать security, observability и cost governance в default platform path.
7. Управлять versioning и deprecation templates/policies как частью platform lifecycle.
8. Снижать cognitive load: платформа должна упрощать path, а не навешивать еще один обязательный ritual.

Что меняется с AI-агентами:

- Пользователем платформы теперь становится и человек, и агент; capability contract должен быть понятен обоим.
- Golden paths превращаются в machine-callable workflows с явными side effects, approvals и rollback semantics.
- Одних prompt guardrails недостаточно; нужны tool-level validation и deterministic enforcement у capability boundary.

Что это означает для Smart MCP:

- `Tool Capsule` можно рассматривать как базовый platform contract.
- Service catalog Smart MCP должен хранить owner, runbook, SLO, allowed capsules, approval class и data class.
- Имеет смысл ввести platform scorecards для agent readiness: capsule coverage, trace completeness, approval coverage, rollback freshness.

Антипаттерны:

- Portal theater: каталог есть, self-service нет.
- Mandate-first adoption, когда платформа медленнее ручного пути.
- Scorecards ради галочек без связи с incidents, runbooks и delivery outcomes.

### 11.8. TechOps

TechOps - это эксплуатация внутренних ИТ- и workplace-систем как надежного сервиса: endpoints, identity, collaboration stack, internal servers, local/hybrid infrastructure, helpdesk, patching, troubleshooting и support automation [39][40][41].

Практики baseline:

1. Управлять полным lifecycle endpoints: provisioning, enrollment, baseline hardening, patching, compliance, rebuild/retire.
2. Использовать scoped administration и `JIT elevation`, а не standing admin everywhere.
3. Требовать phishing-resistant auth, compliant devices и conditional access для административных операций.
4. Вводить multi-admin approval для high-impact actions: device wipe, script deploy, role changes, security baseline override.
5. Держать unified endpoint security posture: EDR, encryption, firewall, vulnerability remediation, tamper protection.
6. Строить hybrid-work observability: device health, server health, identity signals, reachability, user-visible service health.
7. Делать alerting high-signal: оповещать только о user-visible, risky или budget-threatening conditions.
8. Формализовать runbooks и troubleshooting guides так, чтобы они были пригодны и человеку, и машине.
9. Делать automation осторожно: canary, rollback, break-glass, post-change review, blast-radius segmentation.
10. Соблюдать employee privacy и data minimization в support и monitoring flows.

Что меняется с AI-агентами:

- Нужен режим `read-first, evidence-first, execute-last`: агент сначала собирает факты и строит plan.
- Агент должен работать через ограниченные connectors к MDM, EDR, CMDB, inventory и ticketing, а не через один супертокен.
- Pause/resume и handoff становятся обязательными: далеко не все TechOps actions безопасно делать в одной сессии без checkpoint.

Что это означает для Smart MCP:

- Полезно выделить классы TechOps capsules: `observe`, `diagnose`, `propose`, `remediate`, `destructive`.
- Для `wipe`, `script deploy`, `privilege change`, `connector auth change` нужны multi-admin approval и ticket binding.
- После каждого remediation run Smart MCP должен сохранять after-action artifact: что было проверено, что выполнено, что откатить, что осталось вручную.

Антипаттерны:

- Один agent runtime со standing admin credentials ко всему внутреннему estate.
- Автономная remediation без approval boundary.
- Agent access к employee data без classification, purpose limitation и audit.

---

## 12. Рекомендации для Smart MCP Cloud Control Plane

### 12.1. Product positioning

Smart MCP стоит позиционировать не как "AI DevOps autopilot", а как governance-first agent DevOps control plane.

Рабочая формулировка:

> Smart MCP gives DevOps agents the right tools, context and permissions for the current task, while keeping cloud actions plan-first, auditable and policy-controlled.

На русском:

> Smart MCP дает DevOps-агентам только нужные инструменты, контекст и права для текущей задачи, сохраняя cloud-действия plan-first, аудируемыми и управляемыми политиками.

### 12.2. Architecture implications

Для Smart MCP приоритетны следующие архитектурные решения:

1. Dynamic Tool Capsule вместо статического списка MCP tools.
2. Deterministic policy после LLM selection.
3. Call-time policy re-evaluation перед каждым tool call.
4. Gated dangerous tools: confirmation и approval отдельно.
5. Provider-aware planning profiles.
6. Agent identity в audit model.
7. PR/plan-first artifacts вместо direct apply.
8. Observability spans для LLM, routing, tool calls, policy и artifact generation.
9. Billing and cost guardrails для LLM tokens, CI minutes и cloud cost deltas.
10. Evaluation suite для tool selection, safety, artifact quality и prompt injection resistance.

### 12.3. Tool taxonomy для DevOps-агентов

Рекомендуемая классификация internal/external tools:

| Category | Examples | Default policy |
|---|---|---|
| explain | docs.search, runbook.explain | allowed |
| observe | logs.query, metrics.read, cloud.inventory | read-only allowed |
| plan | architecture.plan, terraform.plan, cost.estimate | allowed with scope |
| review | security.review, policy.check, dependency.review | allowed |
| propose | github.create_branch, github.open_pr | allowed with repo scope |
| mutate-low | deploy.staging, restart.dev_service | confirmation |
| mutate-high | terraform.apply, iam.update, public_endpoint.create | approval + confirmation |
| destructive | delete_resource, rotate_prod_secret, drop_db | blocked by default |

### 12.4. Default policies

Рекомендуемый baseline:

```yaml
workspace_default_mode: plan_only
agent_default_cloud_access: read_only
dangerous_tools_visible: false
mutating_tools_require_confirmation: true
l4_l5_tools_require_approval: true
production_requires_human_approval: true
agent_self_approval_allowed: false
secret_read_tools_allowed: false
external_network_default: deny
long_lived_cloud_secrets_allowed: false
pr_required_for_iac_changes: true
policy_failure_behavior: deny
```

### 12.5. MCP-specific controls

MCP spec говорит, что hosts should obtain explicit user consent before tool invocation and users should understand what each tool does [18]. Для Smart MCP это стоит сделать не только UI-текстом, а протоколом:

- tool annotations: readOnlyHint, destructiveHint, idempotentHint;
- risk metadata в Tool Capsule;
- structured `confirmation_required` output;
- explicit `smartmcp.confirm_tool_call` tool;
- arguments hash binding;
- one-time confirmation tokens;
- audit event before and after execution;
- deny stale capsule or tampered arguments.

### 12.6. UI implications

Для DevOps/AI-agent UX лучше не прятать governance в chat. Пользователь должен видеть:

- активный mode: read-only / plan-only / apply-with-approval;
- selected tools;
- hidden/gated tools and reasons;
- agent run trace;
- generated artifacts;
- cost/security findings;
- approval state;
- audit event IDs;
- recovery actions.

Chat собирает intent. Evidence surfaces управляют доверием.

---

## 13. Roadmap внедрения практик в Smart MCP

### Phase 1. Safety baseline

- Закрепить `plan_only` как workspace default.
- Добавить `confirmation_required` как отдельное состояние policy.
- Реализовать ToolConfirmationRequest с arguments hash и TTL.
- Запретить agent self-approval для L4/L5.
- Добавить audit events для confirmation/approval/tool execution.
- Добавить tests на blocked hidden tool bypass.

### Phase 2. Agent DevOps PR loop

- Интеграция с GitHub PR workflow.
- Agent-authored PR template.
- Policy checks for changed files.
- CODEOWNERS recommendations for `.github/workflows`, IaC and policy paths.
- CI summary cards: tests, scans, cost, security.
- No direct production apply.

### Phase 3. Observability and AgentOps

- OpenTelemetry spans for LLM/context/tool calls.
- Agent run table/dashboard.
- Metrics: task completion, merge rate, blocked calls, token cost, CI minutes.
- Trace link from prompt to PR/artifact/audit.
- Alerting on unusual agent behavior.

### Phase 4. Provider-aware platform engineering

- ProviderCatalogService and ProviderCapabilityRegistry as runtime truth.
- Provider profiles for AWS, DigitalOcean, Azure, GCP, Hetzner.
- Provider-specific cost/security heuristics.
- No silent AWS fallback.
- Multicloud comparison workflow.

### Phase 5. Supply chain hardening

- SLSA provenance for Smart MCP artifacts.
- SBOM for backend/frontend/container images.
- Pin GitHub Actions and review workflow dependencies.
- OIDC cloud auth.
- Ephemeral or JIT self-hosted runners where needed.
- Dependency review and Scorecards.

### Phase 6. AI security evaluation

- Prompt injection test corpus for DevOps prompts.
- Tool selection precision benchmark.
- Dangerous tool exposure tests.
- Secret leakage tests.
- Policy bypass red-team scenarios.
- Regression gates for LLM prompt/router changes.

---

## 14. Anti-patterns

1. Давать агенту полный cloud API "потому что policy потом разберется".
2. Использовать AI для ускорения code generation без инвестиций в tests и platform quality.
3. Разрешать agent-authored changes напрямую в main или production.
4. Считать passing CI достаточным review для infrastructure changes.
5. Хранить long-lived cloud secrets в agent runtime.
6. Давать MCP servers доступ к широкому filesystem/network без allowlist.
7. Позволять агенту менять workflow/security/IaC files без CODEOWNERS.
8. Не логировать prompt/context/tool calls, а потом пытаться расследовать incident.
9. Измерять успех AI DevOps по количеству сгенерированных строк или PR.
10. Прятать blocked/gated tools от пользователя без объяснения.

---

## 15. Практический checklist

### Для каждой команды, внедряющей AI-agent DevOps

- [ ] Есть DORA baseline на уровне service/application.
- [ ] CI feedback для обычного изменения занимает меньше 10 минут или есть план сокращения.
- [ ] Flaky tests отслеживаются и чинятся как production risk.
- [ ] Агент работает через branch/PR, не через direct main changes.
- [ ] Агент не может approve свой PR.
- [ ] Workflow/IaC/security policy paths защищены CODEOWNERS.
- [ ] Cloud credentials выдаются через OIDC или другой short-lived механизм.
- [ ] Production secrets недоступны до environment approval.
- [ ] MCP tools имеют risk metadata.
- [ ] Dangerous tools требуют confirmation/approval или blocked by default.
- [ ] Все agent runs пишут audit trail.
- [ ] Есть metrics по agent PR outcomes, not just activity.
- [ ] Есть prompt injection и tool abuse tests.
- [ ] Есть SLO/error budget policy для замедления изменений при нестабильности.

### Для Smart MCP как продукта

- [ ] Tool Capsule является центральной security boundary.
- [ ] LLM не может разрешить tool, запрещенный deterministic policy.
- [ ] Call-time policy re-evaluation включена для всех tool calls.
- [ ] Confirmation привязан к session/capsule/tool/arguments hash.
- [ ] Approval является scoped grant, а не просто записью в UI.
- [ ] Provider selection не имеет silent AWS fallback.
- [ ] Cost/security review выполняются до PR/deploy.
- [ ] Agent identity есть в каждом audit event.
- [ ] UI показывает selected/hidden/gated tools и причины.
- [ ] Evaluation suite запускается при изменении LLM prompt, router или policy.

---

## 16. Заключение

AI-agent DevOps работает, когда агент встроен в уже хорошую delivery-систему. Он должен ускорять маленькие безопасные изменения, улучшать тесты, готовить планы, открывать PR, собирать диагностику и объяснять policy decisions. Он не должен становиться новым root-пользователем в облаке.

Для Smart MCP это не ограничение, а преимущество. Рынку нужны не еще одни cloud tools для агента, а control plane, который умеет выбирать минимальный tool surface, объяснять риски, требовать подтверждение, писать audit и держать агента внутри plan-first workflow.

Если свести все к одной инженерной фразе:

> AI-agent DevOps должен быть быстрым на безопасных путях и медленным на опасных.

---

## References

[1] DORA. "Accelerate State of DevOps Report 2024." https://dora.dev/research/2024/dora-report/  
[2] Google Cloud. "2025 DORA State of AI-assisted Software Development report." https://cloud.google.com/resources/content/2025-dora-ai-assisted-software-development-report  
[3] DORA. "Capabilities: Platform engineering." https://dora.dev/capabilities/platform-engineering/  
[4] DORA. "DORA's software delivery performance metrics." https://dora.dev/guides/dora-metrics/  
[5] DORA. "Capabilities: Continuous delivery." https://dora.dev/capabilities/continuous-delivery/  
[6] DORA. "Capabilities: Test automation." https://dora.dev/capabilities/test-automation/  
[7] Google SRE. "Service Level Objectives." https://sre.google/sre-book/service-level-objectives/  
[8] Google SRE Workbook. "Example Error Budget Policy." https://sre.google/workbook/error-budget-policy/  
[9] OpenGitOps. "GitOps Principles." https://opengitops.dev/  
[10] OpenTelemetry. "Observability primer." https://opentelemetry.io/docs/concepts/observability-primer/  
[11] SLSA. "Producing artifacts." https://slsa.dev/spec/v1.1/requirements  
[12] GitHub Docs. "About GitHub Copilot cloud agent." https://docs.github.com/en/copilot/concepts/about-copilot-coding-agent  
[13] GitHub Docs. "Secure use reference for GitHub Actions." https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions  
[14] GitHub Docs. "Deploying with GitHub Actions." https://docs.github.com/en/actions/use-cases-and-examples/deploying/deploying-with-github-actions  
[15] OWASP. "OWASP Top 10 for Large Language Model Applications / GenAI Security Project." https://owasp.org/www-project-top-10-for-large-language-model-applications/  
[16] NIST. "AI Risk Management Framework." https://www.nist.gov/itl/ai-risk-management-framework  
[17] CISA. "Secure-by-Design." https://www.cisa.gov/resources-tools/resources/secure-by-design  
[18] Model Context Protocol. "Specification 2025-06-18." https://modelcontextprotocol.io/specification/2025-06-18  
[19] NIST. "SP 800-204D: Strategies for the Integration of Software Supply Chain Security in DevSecOps CI/CD Pipelines." https://csrc.nist.gov/pubs/sp/800/204/d/final  
[20] OWASP. "CI/CD Security Cheat Sheet." https://cheatsheetseries.owasp.org/cheatsheets/CI_CD_Security_Cheat_Sheet.html  
[21] OWASP. "AI Agent Security Cheat Sheet." https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html  
[22] AWS. "Operational Excellence Pillar." https://docs.aws.amazon.com/wellarchitected/latest/operational-excellence-pillar/welcome.html  
[23] AWS. "Reliability Pillar." https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/welcome.html  
[24] Yandex Cloud. "Instance groups." https://yandex.cloud/en/docs/compute/concepts/instance-groups/  
[25] Yandex Cloud. "Security groups in Yandex Virtual Private Cloud." https://yandex.cloud/en/docs/vpc/concepts/security-groups  
[26] OpenConfig. "OpenConfig." https://www.openconfig.net/  
[27] IETF. "RFC 9315: Intent-Based Networking - Concepts and Definitions." https://www.rfc-editor.org/rfc/rfc9315.html  
[28] Open Policy Agent. "OPA documentation." https://www.openpolicyagent.org/docs/latest/  
[29] Microsoft Learn. "Automation in Microsoft Sentinel." https://learn.microsoft.com/en-us/azure/sentinel/automation/automation  
[30] CISA. "Known Exploited Vulnerabilities Catalog." https://www.cisa.gov/known-exploited-vulnerabilities-catalog  
[31] OpenTelemetry. "GenAI Semantic Conventions repository." https://github.com/open-telemetry/semantic-conventions-genai  
[32] LaunchDarkly. "Experimentation." https://launchdarkly.com/docs/home/experimentation  
[33] Google Cloud Deploy. "Deploy strategies: canary deployments." https://docs.cloud.google.com/deploy/docs/deployment-strategies/canary  
[34] Firebase. "A/B Testing with Remote Config." https://firebase.google.com/docs/ab-testing/abtest-config  
[35] CNCF TAG App Delivery. "CNCF Platforms White Paper." https://tag-app-delivery.cncf.io/whitepapers/platforms/  
[36] Backstage. "Software Catalog." https://backstage.io/docs/features/software-catalog/  
[37] Backstage. "Software Templates." https://backstage.io/docs/features/software-templates/  
[38] Atlassian. "Internal Developer Platform: benefits and best practices." https://www.atlassian.com/developer-experience/internal-developer-platform  
[39] Microsoft Learn. "Endpoint security in Microsoft Intune." https://learn.microsoft.com/en-us/intune/device-security/endpoint-security-policies  
[40] Microsoft Learn. "Windows Autopilot documentation." https://learn.microsoft.com/en-us/autopilot/  
[41] CISA. "Careful Adoption of Agentic AI Services." https://www.cisa.gov/resources-tools/resources/careful-adoption-agentic-ai-services
