# Business Requirements Document (BRD)

# Smart MCP Cloud Control Plane

**Версия:** 1.0  
**Дата:** 25 мая 2026  
**Язык:** русский  
**Статус:** черновик для обсуждения с инвесторами, продуктовой командой и техническими стейкхолдерами  
**Проект:** Smart MCP Cloud Control Plane  
**Категория:** AI-agent infrastructure / Cloud DevOps / MCP Gateway / Cloud Control Plane / Platform Engineering  

---

## 1. Executive Summary

**Smart MCP Cloud Control Plane** — это безопасный интеллектуальный слой между AI-агентами и облачной инфраструктурой AWS, Azure, Google Cloud, Digital Ocean, Alibaba, Hetzner и других. Продукт позволяет AI-агентам работать с cloud-инструментами не напрямую и не через полный список сотен (в том числе небезопасных для неопытного пользователя) API, а через **контекстно отобранный, ограниченный и проверяемый набор инструментов**, соответствующий конкретной задаче, правам пользователя и политике организации.

Ключевая идея:

> AI-агенту пользователя, желающего задеплоить свой код в облако не нужно видеть весь AWS/Azure/GCP API. Ему нужно получить только те инструменты, которые релевантны текущей задаче, безопасны в текущем режиме доступа и соответствуют политике компании.

Продукт решает три связанные проблемы:

1. **Cloud complexity** — компании используют несколько облаков, десятки сервисов и множество DevOps/FinOps/Security-инструментов.
2. **MCP/tool overload** — AI-агенты перегружаются большим количеством tool definitions и ошибаются при выборе инструментов.
3. **Риск автономных cloud actions** — прямой доступ AI-агента к облачной инфраструктуре опасен: возможны ошибки IAM, публичные ресурсы, runaway costs, удаление production-ресурсов, нарушение compliance.

Smart MCP Cloud Control Plane работает как **умный MCP-брокер и policy-aware gateway**:

- анализирует внешний запрос пользователя или AI-агента;
- определяет намерение: architecture, deploy, audit, troubleshoot, cost optimization, migration   и другие;
- выбирает минимальный релевантный набор cloud/IaC/security/cost tools;
- скрывает нерелевантные и "опасные"  инструменты;
- применяет режим доступа: read-only, plan-only, review, apply-with-approval;
- генерирует Terraform/CDK/Pulumi/OpenTofu;
- выполняет cost/security/compliance checks;
- создаёт audit trail каждого действия;
- поддерживает human-in-the-loop approvals;
- позволяет безопасно подключать AI-агентов к AWS, Azure, Google Cloud и смежным DevOps-инструментам.

---

## 2. Предпосылки и обоснование

### 2.1. Проблема cloud complexity

Современная облачная инфраструктура стала слишком сложной даже для технических команд. По данным HashiCorp Cloud Complexity Report 2025, 52% организаций называют cloud complexity одной из главных проблем, 42% указывают poor visibility как крупный барьер управления инфраструктурой, а для управления cloud environments в среднем используется 5+ инструментов и сервисов.

Это означает, что проблема уже не только в нехватке DevOps-экспертизы, а в системном росте сложности: команды используют несколько cloud providers, разные IaC-стэки, CI/CD, observability, security scanners, FinOps-инструменты и внутренние approval-процессы.

### 2.2. Проблема cloud spend и waste

Flexera State of the Cloud 2026 указывает, что estimated wasted cloud spend вырос до 29%. В 2026 году GenAI стал одним из наиболее распространённых public cloud workloads, что дополнительно усложняет прогнозирование расходов и контроль бюджета.

Для Smart MCP Cloud Control Plane это создаёт прямой бизнес-кейс: агентный cloud-control слой должен не только выполнять действия, но и оценивать cost impact до выполнения изменений.

### 2.3. Рост AI-агентов

Рынок AI agents, по данным MarketsandMarkets, оценивается в $7.84B в 2025 году и прогнозируется до $52.62B к 2030 году. Но чем больше AI-агенты переходят от генерации текста и кода к выполнению реальных операций, тем важнее безопасные протоколы доступа к внешним системам.

Cloud infrastructure — один из самых ценных и рискованных доменов для агентного доступа. Ошибка агента может стоить дороже, чем ошибка в обычном SaaS-workflow.

### 2.4. MCP как новый интерфейс доступа агентов к инструментам

Model Context Protocol позволяет MCP-серверам предоставлять tools, которые language models могут вызывать для работы с внешними системами: API, базами данных, вычислениями, DevOps-инструментами и cloud services. В MCP tool имеет name, description, inputSchema, outputSchema/structured content и дополнительные metadata/annotations.

Крупные cloud-провайдеры уже начали внедрять MCP:

- AWS выпустила Cloud Control API MCP Server для natural-language infrastructure management;
- Azure MCP Server позволяет AI agents interact with Azure resources через natural language commands;
- Google Cloud развивает managed/remote MCP servers для продуктов Google Cloud.

Это подтверждает, что MCP становится важным интерфейсом для AI-to-cloud взаимодействия.

### 2.5. Проблема MCP/tool overload

Anthropic прямо описывает проблему: при росте количества MCP-серверов и tools загрузка всех tool definitions в context window замедляет агентов, повышает стоимость и ухудшает выбор инструментов. Tool Search Tool решает это через динамическое обнаружение и загрузку только релевантных tools.

Smart MCP Cloud Control Plane переносит эту идею в cloud infrastructure: не просто tool search, а **risk-aware, policy-aware, cloud-specialized tool routing**.

---

## 3. Product Vision

### 3.1. Видение продукта

Создать стандартный безопасный control plane для AI-агентов, работающих с cloud infrastructure.

Продукт должен стать:

- **MCP broker** для AWS/Azure/GCP/IaC/FinOps/Security tools;
- **smart tool router**, c llm (через openrouter) который подбирает инструменты под задачу;
- **security boundary** между агентом и реальными cloud credentials;
- **audit/control layer** для enterprise adoption of AI agents;
- **DevOps copilot infrastructure layer** для small teams, которым нужен безопасный AWS/Azure/GCP запуск без полноценной platform team.

### 3.2. One-liner

**Smart MCP Cloud Control Plane gives AI agents the right cloud tools, permissions and context — without giving them unrestricted access to AWS, Azure or Google Cloud.**

На русском:

**Smart MCP Cloud Control Plane даёт AI-агентам только нужные cloud-инструменты, права и контекст — без прямого и неограниченного доступа к AWS, Azure или Google Cloud.**

---

## 4. Business Objectives

### 4.1. Цели бизнеса

1. Создать новый продуктовый слой на пересечении MCP, AI agents, DevOps, cloud security и platform engineering.
2. Сократить cloud-DevOps burden для small teams на 30–50% по времени setup/review.
3. Предоставить enterprise-командам безопасный способ допустить AI-агентов к cloud operations.
4. Снизить риск нерелевантных/опасных tool calls за счёт dynamic tool discovery, policy filtering и approvals.
5. Создать SaaS-продукт с возможностью self-hosted/VPC/enterprise deployment.
6. Достичь product-led adoption через GitHub/Cursor/Claude Code/VS Code workflows и затем перейти к enterprise sales.

### 4.2. Цели MVP

MVP должен доказать, что продукт:

- понимает cloud-related intent пользователя;
- выбирает релевантные tools из большого registry;
- создаёт ограниченную virtual MCP session;
- поддерживает AWS-first сценарий;
- генерирует IaC plan без применения изменений;
- оценивает cost/security risks;
- ведёт audit log;
- поддерживает approval перед mutating actions.

### 4.3. Измеримые бизнес-результаты

| Метрика | Целевое значение для MVP / раннего продукта |
|---|---:|
| Время от подключения AWS account до первого полезного plan | < 15 минут |
| Снижение tool definitions, видимых агенту | 80–95% |
| Точность выбора релевантных tools по тестовым сценариям | > 85% |
| Доля действий в safe plan-only режиме | > 90% на раннем этапе |
| Время генерации architecture + IaC + cost/security summary | < 3 минут для типового сценария |
| Количество команд в beta | 20–50 |
| Конверсия beta → paid | 10–20% |
| NPS от DevOps/Founders сегмента | > 40 |
| ARR через 12 месяцев после запуска | $0.5M–2M в базовом сценарии |

---

## 5. Scope

### 5.1. In Scope для MVP

MVP фокусируется на AWS-first, но архитектура должна быть multicloud-ready.

В MVP входят:

1. **MCP-compatible gateway**
   - приём запросов от MCP clients;
   - публикация динамического списка tools;
   - проксирование tool calls;
   - structured tool outputs.

2. **Tool Registry**
   - каталог tools с metadata;
   - provider: AWS / Terraform / Cost / Security / Diagram;
   - risk level;
   - required permissions;
   - supported mode: read-only / plan-only / apply.

3. **Intent Classifier**
   - определение типа задачи:
     - architecture planning;
     - IaC generation;
     - cost estimate;
     - security review;
     - cloud inventory;
     - migration planning;
     - troubleshooting;
     - deployment plan.

4. **Smart Tool Router**
   - semantic + keyword tool + intent-based semantic search;
   - top-K selection;
   - policy filtering;
   - risk filtering;
   - generation of Tool Capsule.

5. **Virtual MCP Session / Tool Capsule**
   - временный session-specific MCP surface;
   - агент видит только нужные tools;
   - опасные tools hidden by default user policy.

6. **AWS integration**
   - read-only discovery first;
   - планирование архитектуры;
   - IaC generation;
   - CloudFormation/Terraform schema-aware support;
   - initial support for ECS/Fargate, RDS, S3, CloudFront, IAM, VPC, CloudWatch
   - implementation after user's confirm.

7. **IaC generation**
   - Terraform/OpenTofu first;
   - optional CDK/Pulumi in later stages;
   - templates for common startup workloads.

8. **Cost Estimation**
   - rough monthly cost estimate;
   - warnings for potentially expensive components;
   - budget constraints;
   - cost comparison of architecture alternatives.

9. **Security Review**
   - IAM risk summary;
   - public exposure checks;
   - network/security group review;
   - secrets handling warnings;
   - least-privilege recommendations.

10. **Approval Workflow**
    - plan-only by default;
    - apply/mutate requires explicit approval;
    - dangerous operations blocked by default.

11. **Audit Log**
    - who/which agent made request;
    - selected tools;
    - input arguments;
    - output summary;
    - approval status;
    - policy decisions.

12. **Dashboard**
    - connected accounts;
    - active sessions;
    - tool capsules;
    - audit events;
    - policies;
    - usage metrics.

### 5.2. Out of Scope для MVP

Не входят в MVP:

- полная автоматическая автономная эксплуатация production;
- direct unattended terraform apply без approval;
- полноценный Kubernetes/EKS day-2 operations;
- full compliance automation for SOC2/HIPAA/PCI;
- multi-cloud parity для AWS/Azure/GCP на первом этапе;
- собственная FinOps-платформа уровня CloudHealth/Flexera;
- замена Terraform Cloud/Spacelift/env0;
- полноценная observability/AIOps система;
- managed incident response;
- secret scanning на уровне full enterprise DLP;
- сложная role hierarchy уровня крупного IAM-провайдера.

---

## 6. Stakeholders

| Группа | Интерес |
|---|---|
| SoloFounders / CTO small teams | быстро и безопасно запустить cloud infra без найма DevOps |
| DevOps / Platform engineers | уменьшить ручную рутину, стандартизировать IaC, снизить риск AI-agent actions |
| Security engineers | контролировать доступ агентов, approval, audit, IAM/network/security policies |
| FinOps / CFO | снизить waste, видеть cost impact до изменений |
| Developers | получать безопасные cloud tools прямо из IDE/agent workflow |
| Enterprise IT / Compliance | self-hosting, RBAC, audit, retention, approval, SSO |
| MSP / Cloud agencies | ускорить типовые cloud builds для клиентов |
| Investors | новая категория на стыке AI agents, MCP, cloud DevOps и governance |

---

## 7. Target Users and Personas

### 7.1. Persona 1: Solo founder / technical founder

**Профиль:** строит SaaS или AI-продукт, умеет кодить, но не хочет тратить недели на AWS.  
**Боль:** “Мне нужно production-safe AWS, но я не хочу разбираться в IAM/VPC/ALB/ECS/RDS по 50 часов.”  
**Ценность продукта:** готовый architecture plan + Terraform + cost/security review.  
**Критичный сценарий:** “Разверни FastAPI + Postgres + Redis + S3 uploads до $200/month.”

### 7.2. Persona 2: Small SaaS CTO

**Профиль:** 5–15 разработчиков, нет dedicated platform team.  
**Боль:** DevOps bottleneck, flaky infra, unpredictable AWS bill.  
**Ценность продукта:** ускорение review, стандартизация infrastructure templates, cost guardrails.  
**Критичный сценарий:** “Создай staging/prod architecture для B2B SaaS, с backup, monitoring, rollback.”

### 7.3. Persona 3: Platform Engineer

**Профиль:** отвечает за инфраструктуру в растущей компании.  
**Боль:** разработчики хотят AI agents и self-service, но нельзя дать им прямой доступ к cloud.  
**Ценность продукта:** безопасный policy-aware AI access layer.  
**Критичный сценарий:** “Разработчик через агент запрашивает новый сервис, а система даёт только разрешённые tools и создаёт PR.”

### 7.4. Persona 4: Security Engineer

**Профиль:** отвечает за IAM, compliance, audit.  
**Боль:** AI agents могут вызвать опасные tools, создать публичный bucket, изменить IAM, удалить ресурсы.  
**Ценность продукта:** risk-aware permissions, approval, audit, hidden dangerous tools.  
**Критичный сценарий:** “Запретить агентам любые mutating actions без human approval и policy pass.”

### 7.5. Persona 5: MSP / Cloud Consultancy

**Профиль:** делает типовые AWS/Azure/GCP инфраструктуры для клиентов.  
**Боль:** много повторяющихся cloud builds, ручной Terraform, ревью, оценка стоимости.  
**Ценность продукта:** ускорение presales, assessment, architecture design, IaC generation.  
**Критичный сценарий:** “Для клиента с Django/Postgres/worker/S3 сгенерировать AWS blueprint и cost estimate за 15 минут.”

---

## 8. Business Problem Statement

Текущая ситуация:

1. AI-агенты уже используются в coding/dev workflows.
2. Cloud infrastructure остаётся сложной и опасной областью.
3. MCP делает подключение инструментов к агентам проще, но при росте числа tools возникает tool overload.
4. Нативные cloud MCP-серверы дают доступ к AWS/Azure/GCP, но не решают полностью:
   - intent-based tool selection;
   - cloud-risk filtering;
   - dynamic minimal tool surface;
   - cross-cloud comparison;
   - unified audit and approvals;
   - IaC/cost/security orchestration.

Проблема:

> Организации не могут безопасно дать AI-агентам cloud-инструменты без риска перегрузки контекста, ошибочного выбора инструментов и небезопасных операций с инфраструктурой.

Бизнес-возможность:

> Создать горизонтальный, но cloud-specialized control plane, который делает AI-agent cloud operations безопасными, контролируемыми и экономически полезными.

---

## 9. Product Positioning

### 9.1. Категория

**AI-native Cloud Control Plane / Smart MCP Broker for Cloud Infrastructure**

### 9.2. Основное обещание

> Give AI agents the right cloud tools, not all cloud tools.

### 9.3. Дифференциация

| Обычный MCP server | Smart MCP Cloud Control Plane |
|---|---|
| отдаёт фиксированный список tools | динамически выбирает tools под запрос |
| не знает бизнес-контекст задачи | анализирует intent, budget, stack, risk |
| exposes tools to agent | exposes minimal tool capsule |
| weak policy model | risk-aware policy enforcement |
| no cloud-specific reasoning | понимает AWS/Azure/GCP/IaC/cost/security |
| no unified audit | полный audit trail |
| no A2A readiness | specialist agents orchestration-ready |

---

## 10. Key Use Cases

### Use Case 1: AWS launch plan for SaaS

**Запрос:**  
“Нужно развернуть FastAPI + Postgres + Redis + S3 uploads на AWS, бюджет $300/month, production через 2 месяца.”

**Система должна:**

1. Определить intent: architecture + IaC + cost + security.
2. Выбрать tools:
   - architecture recommender;
   - AWS ECS/RDS/S3 planner;
   - Terraform generator;
   - cost estimator;
   - security reviewer;
   - rollback planner.
3. Скрыть dangerous tools:
   - terraform apply;
   - delete resources;
   - IAM admin policies.
4. Сгенерировать:
   - architecture decision record;
   - Terraform plan;
   - cost estimate;
   - security warnings;
   - rollback checklist.

### Use Case 2: Cloud cost review

**Запрос:**  
“Почему у нас вырос AWS bill за последний месяц?”

**Система должна:**

1. Выбрать read-only tools.
2. Просканировать cost/resource metadata.
3. Выявить:
   - NAT Gateway costs;
   - overprovisioned RDS;
   - unused EBS/snapshots;
   - idle load balancers;
   - high data transfer.
4. Вернуть summary + recommended next actions.
5. Не раскрывать агенту mutating tools без approval.

### Use Case 3: Security review before deploy

**Запрос:**  
“Проверь Terraform PR перед merge.”

**Система должна:**

1. Выполнить IaC validation.
2. Проверить IAM, security groups, public exposure.
3. Оценить cost impact.
4. Создать PR comment.
5. Заблокировать merge при critical policy violation, если включена enforcement policy.

### Use Case 4: Multicloud workload comparison

**Запрос:**  
“Где дешевле и проще запустить AI backend: AWS, Azure или GCP?”

**Система должна:**

1. Определить workload.
2. Сравнить cloud options.
3. Выдать:
   - cost estimate;
   - architecture alternatives;
   - operational complexity;
   - security/compliance notes;
   - recommended provider for this workload.

### Use Case 5: Agent access governance

**Запрос:**  
“Дай Cursor/Claude Code доступ к cloud tools, но только read-only и plan-only.”

**Система должна:**

1. Создать virtual MCP endpoint.
2. Применить role policy.
3. Скрыть apply/delete/IAM write tools.
4. Вести audit.
5. Показать admin dashboard.

---

## 11. Functional Requirements

### 11.1. MCP Gateway

| ID | Requirement | Priority |
|---|---|---|
| FR-001 | Система должна предоставлять MCP-compatible endpoint для AI clients/agents. | Must |
| FR-002 | Система должна поддерживать tools/list и tools/call lifecycle. | Must |
| FR-003 | Система должна поддерживать динамический список tools на уровне session. | Must |
| FR-004 | Система должна поддерживать structured output для tool results. | Must |
| FR-005 | Система должна уметь уведомлять client о смене tool list, если это поддерживается client/protocol mode. | Should |
| FR-006 | Система должна поддерживать несколько MCP clients: Claude Desktop/Code-like clients, Cursor-like IDE, VS Code/Copilot-compatible workflows, custom agents. | Should |
| FR-007 | Система должна предоставлять one-call onboarding script для первичной интеграции с Claude Code, Cursor и VS Code. | Must |
| FR-008 | Система должна предоставлять текстовый integration guideline и reference flow для custom SDK клиентов. | Must |

### 11.2. Tool Registry

| ID | Requirement | Priority |
|---|---|---|
| FR-010 | Система должна хранить каталог tools с name, description, input schema, output schema. | Must |
| FR-011 | Каждый tool должен иметь metadata: provider, category, stage, risk level, permissions, cost impact, mutability. | Must |
| FR-012 | Система должна поддерживать versioning tools. | Should |
| FR-013 | Система должна поддерживать deprecation/disable tools. | Should |
| FR-014 | Система должна поддерживать tags: aws, azure, gcp, terraform, security, cost, network, database, compute, storage, iam. | Must |
| FR-015 | Система должна поддерживать semantic index of tools. | Must |

### 11.3. Intent Classification

| ID | Requirement | Priority |
|---|---|---|
| FR-020 | Система должна классифицировать внешний запрос по task intent. | Must |
| FR-021 | Система должна выделять cloud provider, workload type, risk mode, budget constraints, compliance constraints. | Must |
| FR-022 | Система должна определять, нужен ли clarification до выбора tools. | Must |
| FR-023 | Система должна возвращать confidence score intent classification. | Should |
| FR-024 | При низкой уверенности система должна выдавать уточняющие вопросы. | Should |
| FR-025 | Система должна использовать системно-сконфигурированный список моделей для intent classification и routing assistance, доступный пользователю для выбора. | Must |
| FR-026 | MVP должен поддерживать модели одного ценового диапазона, включая Qwen 3++, Deepseek 4, GLM и эквиваленты, с Qwen как значением по умолчанию. | Must |
| FR-027 | Система не должна требовать от клиента собственную модель для intent classification в MVP и early commercial stage. | Must |

### 11.4. Smart Tool Router

| ID | Requirement | Priority |
|---|---|---|
| FR-030 | Система должна выбирать top-K tools для текущего запроса. | Must |
| FR-031 | Система должна применять hybrid search: semantic search + keyword/BM25 + rule-based filters. | Must |
| FR-032 | Система должна применять policy filter до раскрытия tools агенту. | Must |
| FR-033 | Система должна скрывать dangerous tools по умолчанию. | Must |
| FR-034 | Система должна поддерживать max tools visible per session. | Must |
| FR-035 | Система должна поддерживать context budget для tool descriptions. | Should |
| FR-036 | Система должна рассчитывать Tool Diet Score: процент скрытых нерелевантных tools и сэкономленного context. | Should |

### 11.5. Tool Capsule / Virtual MCP Session

| ID | Requirement | Priority |
|---|---|---|
| FR-040 | Система должна создавать session-specific Tool Capsule. | Must |
| FR-041 | Tool Capsule должна включать selected tools, hidden tools, policy mode, risk boundaries, session metadata. | Must |
| FR-042 | Tool Capsule должна иметь срок жизни. | Must |
| FR-043 | Tool Capsule должна быть воспроизводимой для audit/replay. | Should |
| FR-044 | Пользователь/admin должен видеть, какие tools раскрыты агенту. | Must |

### 11.6. Cloud Connectors

| ID | Requirement | Priority |
|---|---|---|
| FR-050 | MVP должен поддерживать AWS read-only discovery. | Must |
| FR-051 | MVP должен поддерживать AWS plan-only architecture/IaC generation. | Must |
| FR-052 | Система должна быть архитектурно готова к Azure и GCP. | Must |
| FR-053 | P1 должен добавить Azure connector. | Should |
| FR-054 | P1/P2 должен добавить Google Cloud connector. | Should |
| FR-055 | Система должна использовать least-privilege cloud credentials. | Must |
| FR-056 | Система не должна хранить long-lived cloud secrets в plaintext. | Must |
| FR-057 | В первом commercial release система не должна выполнять cloud apply и direct mutating provisioning actions. | Must |

### 11.7. IaC Generation and Validation

| ID | Requirement | Priority |
|---|---|---|
| FR-060 | Система должна генерировать Terraform/OpenTofu для типовых AWS workloads. | Must |
| FR-061 | Система должна выполнять terraform validate/plan-like checks в безопасном режиме. | Must |
| FR-062 | Система должна поддерживать шаблоны: SaaS web app, AI backend, media upload app. | Must |
| FR-063 | Система должна генерировать architecture decision record. | Must |
| FR-064 | Система должна создавать diagram или diagram spec. | Should |
| FR-065 | Система должна поддерживать PR-based workflow в GitHub. | Should |
| FR-066 | Система должна поддерживать CDK/Pulumi exporters в следующих релизах. | Could |
| FR-067 | MVP и первый commercial release должны поддерживать только Terraform/OpenTofu как основные IaC engines. | Must |

### 11.8. Cost Estimation

| ID | Requirement | Priority |
|---|---|---|
| FR-070 | Система должна оценивать monthly cost для proposed architecture. | Must |
| FR-071 | Система должна выделять high-cost components. | Must |
| FR-072 | Система должна сравнивать варианты архитектуры по стоимости. | Should |
| FR-073 | Система должна учитывать budget limit, заданный пользователем. | Must |
| FR-074 | Система должна предупреждать о типовых cost traps: NAT Gateway, data transfer, overprovisioned DB, idle resources. | Should |

### 11.9. Security and Compliance Review
 
| ID | Requirement | Priority |
|---|---|---|
| FR-080 | Система должна классифицировать tools по risk level. | Must |
| FR-081 | Система должна проверять IAM policies на broad permissions. | Must |
| FR-082 | Система должна проверять public exposure S3/SG/Load Balancers. | Must |
| FR-083 | Система должна выдавать security findings с severity. | Must |
| FR-084 | Система должна поддерживать policy-as-code engine. | Should |
| FR-085 | Система должна поддерживать compliance profiles: baseline, SOC2-ready, HIPAA-like, PCI-like в будущем. | Could |

### 11.10. Approval Workflow

| ID | Requirement | Priority |
|---|---|---|
| FR-090 | Все mutating actions должны требовать approval по умолчанию. | Must |
| FR-091 | Admin должен настраивать approval rules. | Must |
| FR-092 | Approval должен включать diff/plan/cost/security summary. | Must |
| FR-093 | Dangerous operations должны быть blocked by default. | Must |
| FR-094 | Система должна поддерживать Slack/GitHub/email approval notification в будущих версиях. | Should |

### 11.11. Audit and Observability

| ID | Requirement | Priority |
|---|---|---|
| FR-100 | Система должна логировать каждый запрос, выбранные tools и tool calls. | Must |
| FR-101 | Audit log должен включать agent identity, user identity, org, cloud account, input, output summary. | Must |
| FR-102 | Audit log должен  быть экспртируемым в стандартах SIEM. | Should |
| FR-103 | Система должна отображать metrics: tool selection accuracy, tool usage, blocked operations, cost warnings. | Must |
| FR-104 | Система должна поддерживать integration with SIEM/log sinks в enterprise версии. | Could |
| FR-105 | Система НЕ должна сохранять в логах  credentials клиентов. | Must |

### 11.12. Admin and Organization Management

| ID | Requirement | Priority |
|---|---|---|
| FR-110 | Система должна поддерживать organizations/workspaces. | Must |
| FR-111 | Система должна поддерживать users/roles. | Must |
| FR-112 | Система должна поддерживать RBAC на инструменты по их типам. | Must |
| FR-113 | Система должна поддерживать SSO/SAML/OIDC в enterprise версии. | Should |
| FR-114 | Admin должен управлять connected cloud accounts, policies, tokens, sessions. | Must |

### 11.13. Billing and Plans

| ID | Requirement | Priority |
|---|---|---|
| FR-120 | Система должна поддерживать usage tracking. | Must |
| FR-121 | Система должна считать active agents, tool calls, cloud accounts, audit retention, policy packs. | Should |
| FR-122 | Система должна поддерживать free/trial/team/business/enterprise plans. | Should |
| FR-123 | Система должна поддерживать enterprise invoices/custom contracts в будущем. | Could |
| FR-124 | Система должна поддерживать интеграцию с платежными провайдерами для self-serve оплаты подписок и пополнения баланса. | Must |
| FR-125 | Система должна вести баланс организации и/или workspace в денежных единицах и/или внутренних usage credits. | Must |
| FR-126 | Система должна поддерживать ledger всех финансовых операций: пополнение, списание, refund, adjustment, bonus credits, expiration. | Must |
| FR-127 | Система должна списывать usage-based costs за billable events: tool calls, LLM routing tokens, IaC/security/cost reports, premium policy packs и extended audit retention. | Must |
| FR-128 | Система должна блокировать или переводить в restricted mode платные действия при недостаточном балансе согласно billing policy. | Must |
| FR-129 | Система должна поддерживать payment webhooks и идемпотентную обработку событий оплаты. | Must |
| FR-130 | Пользователь/admin должен видеть текущий баланс, историю операций, прогноз расхода и предупреждения о низком балансе. | Must |
| FR-131 | Система должна поддерживать auto top-up, spending limits и budget alerts. | Should |
| FR-132 | Система должна поддерживать invoices, receipts, tax/VAT metadata и export billing data для бухгалтерии. | Should |
| FR-133 | Система должна поддерживать manual balance adjustments для enterprise/custom contracts с audit trail. | Could |

---

## 12. Non-Functional Requirements

### 12.1. Security

| Requirement | Target |
|---|---|
| Шифрование данных at rest | AES-256 или cloud-native equivalent |
| Шифрование данных in transit | TLS 1.2+ / TLS 1.3 preferred |
| Secrets storage | KMS/Vault-backed, no plaintext |
| Access model | least privilege, RBAC, policy-as-code |
| Mutating cloud actions | approval required by default |
| Dangerous actions | blocked unless explicitly allowed |
| Audit | immutable append-only log preferred |
| Tenant isolation | strong logical isolation for SaaS, stronger isolation for enterprise |

### 12.2. Performance

| Requirement | Target |
|---|---:|
| Intent classification latency | < 2 sec p95 |
| Tool routing latency | < 1 sec p95 after registry warm-up |
| Tool Capsule creation | < 2 sec p95 |
| Architecture + IaC + summary generation | < 3 min for MVP templates |
| Dashboard page load | < 2 sec p95 |
| API availability | 99.5% MVP, 99.9% commercial target |

### 12.3. Scalability

Система должна масштабироваться по:

- числу организаций;
- числу connected cloud accounts;
- числу tools в registry;
- числу concurrent MCP sessions;
- объёму audit logs;
- числу AI-agent clients;
- числу IaC plans/security scans.

### 12.4. Reliability

| Requirement | Target |
|---|---|
| Gateway fail-safe mode | read-only fallback |
| Policy engine failure | deny by default |
| Tool router uncertainty | ask clarification / reduce to read-only |
| Cloud API failure | graceful degradation |
| Audit write failure | block mutating actions |
| Approval service failure | block apply/dangerous actions |

### 12.5. Compliance and Privacy

Продукт должен быть готов к:

- SOC2 Type I/II roadmap;
- GDPR-aligned data handling;
- customer-controlled retention;
- enterprise data residency в будущем;
- self-hosted/VPC deployment for sensitive customers;
- BYO LLM / private model routes.

---

## 13. Business Rules

### 13.1. Default Safety Rules

1. Любой новый workspace создаётся в **read-only mode**.
2. `apply`, `delete`, `iam.write`, `network.public_expose`, `secret.read` заблокированы по умолчанию.
3. Mutating tools не показываются агенту без соответствующей policy.
4. Если intent не определён уверенно, система должна задать уточняющий вопрос.
5. Если policy engine недоступен, действие должно быть отклонено.
6. Если audit log не может быть записан, mutating action не выполняется.
7. Любое действие с cost impact выше заданного лимита требует approval.
8. Любая операция, создающая public endpoint, требует approval.
9. Любое изменение IAM policy требует approval.
10. Tool descriptions должны быть минимальными и context-efficient.
11. Все billable events должны проверять доступный баланс или активную подписку до выполнения платного действия.
12. При недостаточном балансе система должна разрешать только free/read-only действия, просмотр billing dashboard и пополнение баланса.
13. Все платежные webhook events должны обрабатываться идемпотентно и записываться в финансовый audit trail.
14. Списание средств или credits должно происходить только после успешного выполнения billable operation или по заранее описанному pricing rule.
15. Пользователь должен получать предупреждения при достижении 80% budget/spending limit и при снижении баланса ниже заданного порога.

### 13.2. Risk Levels

| Уровень | Пример | Поведение |
|---|---|---|
| L0: informational | docs/search/explain | разрешено |
| L1: read-only | list resources, read cost | разрешено при read permission |
| L2: plan-only | terraform plan, architecture simulation | разрешено без apply |
| L3: low-risk mutation | create non-public staging resource | approval |
| L4: high-risk mutation | IAM, VPC, public endpoint, production DB | strict approval + policy pass |
| L5: destructive | delete, rotate critical secrets, expose data | blocked by default |

---

## 14. High-Level Architecture

### 14.1. Логическая архитектура

```text
AI Client / Agent
    |
    | MCP
    v
Smart MCP Gateway
    |
    +-- Auth / Identity
    +-- Intent Classifier
    +-- Policy Engine
    +-- Tool Registry
    +-- Tool Router
    +-- Tool Capsule Manager
    +-- Audit Logger
    |
    +-- Cloud Connectors
    |     +-- AWS Connector
    |     +-- Azure Connector
    |     +-- GCP Connector
    |
    +-- IaC Engine
    |     +-- Terraform/OpenTofu
    |     +-- CDK/Pulumi future
    |
    +-- Cost Engine
    +-- Security Engine
    +-- Approval Service
    +-- Billing / Balance Service
    +-- Payment Provider Integrations
    +-- Dashboard / Admin UI
```

### 14.2. Основной поток

```text
1. Agent sends user request
2. Gateway authenticates agent/user/workspace
3. Intent Classifier extracts task and constraints
4. Policy Engine filters allowed capabilities
5. Tool Router selects relevant tools
6. Tool Capsule Manager creates virtual MCP session
7. Agent receives minimal tool list
8. Agent calls tools
9. Tool results are distilled into structured outputs
10. Mutating actions require approval
11. Billable actions check subscription, balance and spending limits
12. Every event is recorded in audit log
```

---

## 15. Data Requirements

### 15.1. Основные сущности данных

| Entity | Description |
|---|---|
| Organization | клиентская организация |
| Workspace | рабочая область проекта |
| User | пользователь |
| Agent | AI-agent client identity |
| Cloud Account | подключённый AWS/Azure/GCP account/subscription/project |
| Tool | отдельный MCP tool |
| Capability | высокоуровневая возможность |
| Tool Capsule | session-specific tool set |
| Policy | правила доступа и риска |
| Audit Event | запись действия |
| Approval Request | запрос на подтверждение |
| IaC Artifact | generated Terraform/CDK/Pulumi |
| Cost Estimate | оценка стоимости |
| Security Finding | риск/нарушение |
| Architecture Decision Record | объяснение архитектурного решения |
| Subscription | активный тарифный план организации |
| Balance Account | баланс организации/workspace в валюте или usage credits |
| Ledger Transaction | неизменяемая запись финансового движения: charge, credit, refund, adjustment |
| Payment Method | привязанный способ оплаты через платежного провайдера |
| Payment Event | событие от платежной системы: payment succeeded/failed, chargeback, refund, subscription updated |
| Invoice / Receipt | счет, чек или бухгалтерский документ для оплаты и отчетности |
| Spending Limit | лимит расходов по организации, workspace, агенту или периоду |

### 15.2. Data Retention

| Data Type | Free/Team | Business | Enterprise |
|---|---:|---:|---:|
| Audit logs | 7–30 дней | 12 месяцев | custom |
| Tool sessions | 7 дней | 90 дней | custom |
| IaC artifacts | 30 дней | 12 месяцев | custom |
| Cost/security reports | 30 дней | 12 месяцев | custom |
| Raw cloud API outputs | минимально | configurable | customer-controlled |
| Billing ledger | 3–7 лет или по требованиям юрисдикции | 3–7 лет | custom/legal requirement |
| Payment provider events | 12 месяцев | 3–7 лет | custom/legal requirement |
| Invoices/receipts | по налоговым требованиям | по налоговым требованиям | по налоговым требованиям |

---

## 16. Integrations

### 16.1. MVP Integrations

- AWS account via IAM role/OIDC;
- GitHub repo/PR integration;
- Terraform/OpenTofu;
- Slack notifications for approvals (optional);
- payment provider for subscriptions and balance top-ups: Stripe first, Paddle/CloudPayments/YooKassa depending on target geography;
- one-call integration script for Claude Code, Cursor and VS Code;
- text guideline and reference flow for custom SDK integration.

### 16.2. Future Integrations

- Azure MCP / Azure APIs;
- Google Cloud MCP / Google Cloud APIs;
- Pulumi;
- CDK;
- Spacelift/env0/Terraform Cloud;
- Jira/Linear;
- Datadog/New Relic/Grafana;
- SIEM/log sinks;
- SSO/SAML/OIDC;
- Vault/Secrets Manager;
- enterprise billing systems: NetSuite, QuickBooks, Xero, Chargebee, Recurly;
- deeper AWS-native MCP server interoperability.

---

## 17. MVP Product Requirements

### 17.1. MVP Feature Set

1. AWS-first Tool Registry.
2. Smart Tool Router.
3. Dynamic Tool Capsule.
4. Read-only + plan-only modes.
5. One-call onboarding scripts for Claude Code, Cursor and VS Code.
6. Text guideline for custom SDK integration.
7. Terraform generation for 3 templates:
   - SaaS web app;
   - AI backend;
   - media upload app.
8. Cost estimate.
9. Security review.
10. Audit dashboard.
11. Approval for mutating actions.
12. GitHub PR output.
13. Basic billing dashboard with current plan, balance, usage and payment status.
14. Payment provider integration for paid plan activation and balance top-up.
15. System-configured intent model selection with Qwen as default.

### 17.2. MVP Templates

#### Template 1: SaaS Web App

- ECS Fargate/App Runner comparison;
- RDS Postgres;
- ElastiCache optional;
- S3 uploads;
- CloudFront optional;
- CloudWatch logs;
- basic IAM;
- backup plan;
- cost estimate.

#### Template 2: AI Backend

- API service;
- queue;
- worker;
- object storage;
- vector DB option;
- inference endpoint placeholder;
- cost risk warnings;
- GPU/serverless trade-off explanation.

#### Template 3: Media Upload App

- S3;
- CloudFront;
- upload policy;
- transcoding queue;
- worker;
- lifecycle policies;
- storage cost estimate;
- public access review.

---

## 18. Pricing and Packaging

### 18.1. Suggested Plans

| Plan | Price | Target |
|---|---:|---|
| Free | $0 | OSS/solo evaluation |
| Starter | $49/month | solo founder/small team |
| Team | $199/month | small SaaS team |
| Pro | $499/month | growing team |
| Business | $1,500–5,000/month | mid-market |
| Enterprise | $25k–250k/year | enterprise/self-hosted/VPC |

### 18.2. Pricing Metrics

- number of connected cloud accounts;
- number of active agents;
- number of tool calls;
- number of Tool Capsules;
- tokens spent by SmartMCP LLM in smart router and its price;
- audit retention;
- policy packs;
- IaC/security/cost reports;
- balance top-ups and prepaid usage credits;
- overage charges above included plan limits;
- auto top-up threshold and spending limits;
- self-hosted/VPC deployment.

### 18.3. Payment and Balance Model

Smart MCP Cloud Control Plane должен поддерживать гибридную модель монетизации: subscription plan + usage-based balance. Подписка открывает доступ к product tier, лимитам и enterprise features, а баланс используется для переменных затрат: LLM routing, intensive IaC/security/cost reports, premium policy packs, extended audit retention и overage usage.

Ключевые требования к платежной модели:

1. **Payment providers**: Stripe как основной международный провайдер для MVP; Paddle, CloudPayments или YooKassa как возможные альтернативы для отдельных рынков.
2. **Balance account**: баланс хранится на уровне organization, с возможностью в будущем добавить workspace-level sub-balances.
3. **Usage credits**: продукт может использовать внутренние credits для упрощения списаний и промо-кампаний, но пользователь должен видеть понятный денежный эквивалент.
4. **Ledger-first accounting**: каждое изменение баланса записывается как неизменяемая ledger transaction.
5. **Prepaid usage**: пользователь может пополнить баланс вручную или включить auto top-up.
6. **Postpaid enterprise**: Business/Enterprise клиенты могут работать по invoice/custom contract с кредитным лимитом.
7. **Negative balance policy**: при отрицательном балансе система переводит workspace в restricted mode, кроме enterprise accounts с approved credit limit.
8. **Billing transparency**: dashboard должен показывать текущий баланс, forecast до конца billing period, breakdown расходов по агентам/tools/workspaces и историю платежей.
9. **Refunds and chargebacks**: refund/chargeback события должны корректировать ledger и при необходимости ограничивать доступ.
10. **Tax and invoices**: система должна хранить billing profile, tax/VAT metadata, invoices и receipts через платежного провайдера или собственный billing layer.

### 18.4. Billable Events

| Event | Charging model | Notes |
|---|---|---|
| Smart router LLM tokens | usage-based | списание по фактической стоимости модели + margin |
| Tool Capsule creation | included quota + overage | бесплатный лимит зависит от плана |
| Tool calls | included quota + overage | read-only calls могут иметь больший free allowance |
| IaC generation report | per report / included quota | зависит от сложности template |
| Security review report | per report / included quota | premium checks могут быть paid |
| Cost estimation report | per report / included quota | advanced provider calculator integrations могут быть paid |
| Extended audit retention | subscription add-on | хранение сверх лимита плана |
| Policy packs | subscription add-on | SOC2/HIPAA/PCI-like packs |
| Enterprise self-hosted support | contract | invoice/custom billing |

### 18.5. Value-based Justification

Для small SaaS команда может тратить $100k–160k/year на cloud DevOps burden с учётом DevOps-времени, инструментов, консультаций и cloud waste. Если продукт экономит $30k–70k/year, тариф $199–499/month легко окупается.

---

## 19. Go-to-Market Requirements

### 19.1. Initial Beachhead

Лучший стартовый сегмент:

- technical founders;
- AI SaaS startups;
- small cloud-heavy SaaS teams;
- agencies/MSPs;
- Cursor/Claude Code/VS Code agent users.

### 19.2. Wedge

Первый wedge:

> “Connect your AWS account and GitHub repo. Ask your AI agent to design or review infrastructure. Get Terraform, cost estimate, security review and rollback plan — without giving the agent unrestricted AWS access.”

Дополнительный GTM-акцент:

- one-call setup для Claude Code, Cursor и VS Code снижает friction первой интеграции;
- custom SDK guideline даёт путь для platform teams и AI product teams с собственными агентами;
- open-source core повышает доверие developer audience и упрощает early adoption.

### 19.3. Distribution Channels

- GitHub App / GitHub Marketplace;
- MCP server catalogs;
- Product Hunt;
- Cursor/Claude Code/VS Code developer communities;
- AWS startup communities;
- DevOps newsletters;
- Terraform/OpenTofu communities;
- MSP/cloud consultancy partnerships.

### 19.4. Sales Motion

| Stage | Motion |
|---|---|
| MVP / beta | founder-led sales + dev community |
| Early paid | product-led self-serve + GitHub |
| Growth | mid-market sales |
| Enterprise | security-led enterprise sales with self-hosted/VPC |

---

## 20. Competitive Landscape

### 20.1. Direct / adjacent categories

| Category | Examples | Threat |
|---|---|---|
| Generic MCP gateway/registry | Docker MCP Gateway, Kong MCP Registry, Composio, TrueFoundry, agentgateway | могут занять generic control plane |
| Tool discovery / smart MCP | Anthropic Tool Search, Klavis Strata | закрывают context/tool overload |
| Cloud MCP servers | AWS MCP, Azure MCP, Google Cloud MCP | per-cloud providers могут закрыть native layer |
| Cloud architecture/IaC AI | Cloudwright, Pulumi AI/MCP, infra.new-like tools | конкурируют с cloud architect/IaC layer |
| IaC governance | Spacelift, env0, ControlMonkey, Terracotta | конкурируют с review/governance layer |
| PaaS/BYOC | Porter, Flightcontrol, Stacktape | забирают команды, которым не нужен IaC/control |

### 20.2. Differentiation

Smart MCP Cloud Control Plane должен отличаться:

1. Cloud-specific intelligence, а не generic MCP routing.
2. Dynamic tool capsules, а не статический каталог.
3. Risk-aware permissions.
4. IaC + cost + security + rollback в одном workflow.
5. Unified audit across agents and cloud actions.
6. Multi-cloud-ready, но AWS-first execution.
7. Agent-to-agent ready architecture: Architect, FinOps, Security, IaC, Deploy, Rollback agents.

---

## 21. Success Metrics

### 21.1. Product Metrics

| Metric | Target |
|---|---:|
| Tool selection precision | > 85% |
| Tool context reduction | > 80% |
| Successful plan generation rate | > 75% beta, > 90% mature |
| False dangerous tool exposure | 0 critical incidents |
| Average time to first useful result | < 15 minutes |
| Approval completion rate | > 60% for actionable plans |
| Number of active cloud accounts | growth metric |
| Number of active agents | growth metric |

### 21.2. Business Metrics

| Metric | Target |
|---|---:|
| Free-to-paid conversion | 5–15% |
| Team plan ARPA | $199–499/month |
| Gross margin | > 75% SaaS target |
| Net revenue retention | > 110% mature target |
| Churn for paid teams | < 3% monthly early, < 1.5% mature |
| CAC payback | < 12 months |
| ARR 12 months after commercial launch | $0.5M–2M |
| ARR 3–5 years | $20M–80M realistic upside |

---

## 22. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| AWS/Azure/GCP build native full solution | High | neutral multicloud + cross-provider comparison + enterprise governance |
| Generic MCP gateways commoditize routing | Medium/High | cloud-specific policies, cost/security/IaC intelligence |
| LLM selects wrong tool | High | deterministic filters + risk levels + human approval |
| Agent performs dangerous action | Critical | deny-by-default, approval, audit, policy engine |
| Tool results leak sensitive data | High | result distillation, redaction, role-based visibility |
| IaC generated incorrectly | High | validation, policy checks, PR review, templates |
| Cost estimates inaccurate | Medium | ranges, assumptions, cloud calculator integration |
| Security team blocks adoption | High | self-hosted/VPC, SSO, audit, least privilege, no plaintext secrets |
| MVP too broad | High | AWS-first + 3 templates + plan-only |
| Market education required | Medium | position as safe cloud toolbelt/control plane for agents, not abstract MCP |

---

## 23. Roadmap

### Phase 0: Research / Validation

- user interviews with founders, DevOps, platform engineers;
- test 20–30 cloud workflows;
- competitor tracking;
- prototype tool router with mock tools;
- define risk taxonomy.

### Phase 1: MVP AWS-first

- MCP gateway;
- tool registry;
- intent classifier;
- system-configured intent model selection with Qwen default and optional Qwen 3++ / Deepseek 4 / GLM class alternatives;
- tool router;
- AWS connector read-only;
- Terraform generation;
- cost/security summary;
- audit log;
- dashboard;
- one-call onboarding scripts for Claude Code, Cursor and VS Code;
- custom SDK integration guideline;
- GitHub PR output.

### Phase 2: Beta

- real customer AWS accounts;
- 3 production templates;
- approval workflow;
- Slack/GitHub integration;
- policy packs;
- Tool Diet Score;
- feedback loop for tool selection.

### Phase 3: Commercial Launch

- Team/Pro pricing;
- GitHub Marketplace/Product Hunt launch;
- improved templates;
- self-serve onboarding;
- billing;
- logs/analytics;
- no cloud apply in first commercial release; plan/review/PR-first workflow only;
- open-source core launch for developer trust and distribution;
- support flows.

### Phase 4: Multicloud Expansion

- Azure connector;
- GCP connector;
- multicloud comparison;
- provider-specific cost/security rules;
- Pulumi/CDK exporters.

### Phase 5: Enterprise

- SSO/SAML/OIDC;
- private deployment;
- SIEM integration;
- advanced RBAC;
- compliance packs after separate baseline decision;
- customer-managed keys;
- BYO model;
- agent-to-agent specialist workflows.

---

## 24. Acceptance Criteria for MVP

MVP считается успешным, если:

1. Пользователь может подключить AWS account в read-only/plan-only mode.
2. Пользователь может подключить MCP-compatible AI client.
3. Система по запросу создаёт Tool Capsule с не более чем 5–10 релевантными tools.
4. Нерелевантные и dangerous tools не раскрываются агенту.
5. Система генерирует Terraform для одного из трёх templates.
6. Система выдаёт cost estimate и security summary.
7. Mutating action требует explicit approval.
8. Все действия попадают в audit log.
9. Beta-пользователи подтверждают экономию времени в cloud planning/review.
10. Минимум 5 команд готовы платить за Team/Pro plan после beta.

---

## 25. Assumptions

1. MCP будет продолжать развиваться как стандарт подключения AI agents к tools.
2. AI agents будут всё чаще использоваться в developer workflows.
3. Cloud providers продолжат выпускать MCP-серверы, но не создадут нейтральный multicloud governance слой.
4. Small teams нуждаются в безопасной DevOps-автоматизации больше, чем в generic MCP gateway.
5. Enterprise adoption потребует self-hosted/VPC, audit, RBAC и approvals.
6. В первые 12 месяцев продукт должен быть AWS-first, а не пытаться достичь полного multicloud parity.
7. Primary user onboarding должен происходить через one-call setup для Claude Code, Cursor и VS Code, а не через custom integration first.
8. Intent classification должен использовать системно-сконфигурированные модели в одном ценовом диапазоне, с Qwen как default choice.
9. Первый commercial release должен оставаться plan/review-first и не включать cloud apply.
10. Terraform/OpenTofu достаточно для MVP и первого commercial release; CDK/Pulumi откладываются.
11. Open-source core увеличит доверие и adoption среди developer audience.

---

## 26. Decisions and Deferred Questions

### 26.1. Принятые решения

1. **Primary MCP integration approach**: продукт должен предоставить one-call integration script для Claude Code, Cursor и VS Code, а также текстовый guideline для custom SDK. Это означает multi-client-first onboarding вместо выбора одного-единственного primary client.
2. **Intent classification model strategy**: используется системно-сконфигурированный список моделей одного ценового диапазона. Пользователь может выбрать модель из доступного списка, включая Qwen 3++, Deepseek 4, GLM и аналогичные варианты. Значение по умолчанию — Qwen.
3. **Cloud apply in first commercial release**: нет. Первый commercial release остаётся plan-only / review-first / PR-first.
4. **Initial IaC engines**: только Terraform/OpenTofu. CDK/Pulumi — последующие этапы.
5. **Open-source core**: да. Open-source core нужен для доверия developer audience, adoption и distribution.

### 26.2. Отложенные вопросы

1. **Minimal compliance baseline for enterprise beta**: отложить до enterprise discovery и pilot conversations.
2. **Product-led self-hosted community edition**: решение отложено; зависит от open-source core packaging, support cost и GTM strategy.
3. **Depth of AWS-native MCP integration vs direct cloud APIs**: решение отложено; на раннем этапе приоритет за контролируемыми direct integrations и selective interoperability с AWS-native MCP servers там, где это даёт выигрыш в скорости интеграции без потери governance.

### 26.3. Product Owner review: вопросы на полноту BRD

Ниже перечислены вопросы, которые остаются важными для повышения полноты документа перед переходом к PRD, solution design и delivery planning.

1. **Document governance**: кто является document owner, кто approvers, каков review cadence и как ведётся version history?
2. **Product boundary**: какие возможности являются core product, а какие — attached modules или future extensions? Нужно явно разделить MCP gateway, cloud governance, IaC planning, billing layer и open-source core.
3. **Primary user journeys**: какие end-to-end user flows считаются каноническими для MVP: onboarding, connect AWS, connect MCP client, architecture request, PR review, approval, billing top-up, restricted mode?
4. **Roles and permissions model**: какие роли обязательны для MVP и early enterprise: Org Owner, Workspace Admin, Developer, Security Reviewer, Finance Admin, Auditor, External Agent?
5. **Data governance**: какие данные считаются sensitive, что именно хранится, что редактируется/redacted, какие правила retention/deletion/export действуют для prompts, tool outputs, cloud metadata и billing data?
6. **LLM operating model**: может ли organization ограничивать доступные intent-routing models, нужен ли fallback model, каковы правила деградации при model/provider outage?
7. **Billing operations policy**: какие действуют правила failed payment, grace period, dunning, refund policy, chargeback policy, minimum top-up и balance depletion behavior?
8. **Client integration requirements**: что именно должен делать one-call onboarding script, какие платформы поддерживаются, как выполняется rollback/uninstall и как хранится auth configuration?
9. **KPI definitions**: как формально считаются tool selection precision, successful plan generation rate, false dangerous tool exposure, active agents и average time to first useful result?
10. **Dashboard scope**: какие обязательные представления нужны в admin UI для MVP: session explorer, audit explorer, policy view, billing dashboard, approval queue, connected accounts?
11. **Support model**: какие support channels и response expectations будут у Free/Starter/Team/Business/Enterprise планов?
12. **Phase gates**: какие phase exit criteria определяют завершение MVP, Beta, Commercial Launch и Enterprise phases?

### 26.4. Product Owner review: предложения по усилению BRD

1. **Добавить раздел Document Governance** в начало BRD: owner, approvers, version history, review schedule, status model.
2. **Добавить раздел Product Boundaries and Non-Goals**: зафиксировать core product, attached capabilities и explicit non-goals для MVP и первого commercial release.
3. **Добавить раздел Primary User Journeys** с 5–7 каноническими end-to-end сценариями.
4. **Добавить Roles & Permissions Matrix** с правами по ролям на cloud accounts, policies, approvals, billing, audit exports и MCP client access.
5. **Добавить Data Governance and Privacy Model**: data classes, storage policy, redaction policy, deletion/export requests, no-training/BYO-model assumptions.
6. **Добавить LLM Selection and Routing Policy**: default model, allowed model set, org-level restrictions, fallback rules, outage behavior, cost guardrails.
7. **Добавить Client Integration Requirements**: supported environments, one-call setup scope, config update behavior, uninstall flow, compatibility matrix.
8. **Добавить Billing Operations Policy**: dunning, grace period, credit limits, invoice terms, trial conversion rules, tax handling assumptions.
9. **Добавить KPI Definitions Appendix**: единые формулы и правила измерения product/business metrics.
10. **Добавить Phase Exit Criteria** в roadmap или отдельный раздел Program Governance.
11. **Добавить Admin UI Scope**: обязательные dashboard surfaces и минимальные views для MVP.
12. **Добавить Support and SLA Model** для платных и enterprise клиентов.

### 26.5. Product Owner review: замечания по консистентности

1. **Apply vs plan-only**: в ранних разделах местами сохраняется широкий язык про `apply-with-approval`, тогда как later decisions фиксируют no cloud apply in first commercial release. Это нужно унифицировать во всех sections.
2. **IaC engines wording**: в ранних формулировках ещё встречается широкое перечисление Terraform/CDK/Pulumi/OpenTofu; после принятого решения предпочтительнее везде использовать Terraform/OpenTofu first, CDK/Pulumi future.
3. **Compliance framing**: документ говорит о compliance checks и future compliance packs, но enterprise baseline formally deferred. Желательно явно различать security review в MVP и formal compliance automation в later enterprise phases.

---

## 27. Glossary

| Термин | Значение |
|---|---|
| MCP | Model Context Protocol, стандарт подключения AI-приложений к tools/resources/prompts |
| MCP Server | сервер, предоставляющий tools для AI clients |
| MCP Client | компонент агента/приложения, который подключается к MCP server |
| Tool | вызываемая функция/операция, доступная модели |
| Tool Capsule | минимальный task-specific набор tools и правил доступа |
| Smart MCP Broker | интеллектуальный слой выбора, ограничения и проксирования tools |
| Cloud Control Plane | слой управления облачной инфраструктурой |
| IaC | Infrastructure as Code |
| RBAC | Role-Based Access Control |
| Policy-as-Code | формализованные политики доступа/безопасности |
| Plan-only | режим, в котором действия планируются, но не применяются |
| Apply | фактическое изменение инфраструктуры |
| Audit Trail | журнал действий пользователей, агентов и tools |

---

## 28. Приложение: источники и основания

1. Model Context Protocol — Tools specification  
   https://modelcontextprotocol.io/specification/2025-06-18/server/tools

2. Anthropic — Code execution with MCP: building more efficient AI agents  
   https://www.anthropic.com/engineering/code-execution-with-mCP

3. Anthropic — Advanced tool use / Tool Search Tool  
   https://www.anthropic.com/engineering/advanced-tool-use

4. Claude API Docs — Tool Search Tool  
   https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool

5. AWS — Introducing AWS Cloud Control API MCP Server  
   https://aws.amazon.com/blogs/devops/introducing-aws-cloud-control-api-mcp-server-natural-language-infrastructure-management-on-aws/

6. AWS Labs MCP — Cloud Control API MCP Server  
   https://awslabs.github.io/mcp/servers/ccapi-mcp-server

7. Microsoft — Azure MCP Server overview  
   https://learn.microsoft.com/en-us/azure/developer/azure-mcp-server/overview

8. Google Cloud — Supported products for Google Cloud MCP servers  
   https://docs.cloud.google.com/mcp/supported-products

9. HashiCorp — 2025 Cloud Complexity Report  
   https://www.hashicorp.com/en/cloud-complexity-report

10. Flexera — 2026 State of the Cloud Report  
   https://info.flexera.com/CM-REPORT-State-of-the-Cloud

11. Flexera Blog — 2026 State of the Cloud / wasted cloud spend  
   https://www.flexera.com/blog/finops/flexera-2026-state-of-the-cloud-report-the-convergence-of-cloud-and-value/

12. MarketsandMarkets — AI Agents Market 2025–2030  
   https://www.marketsandmarkets.com/Market-Reports/ai-agents-market-15761548.html

---

## 29. Краткое резюме для передачи команде

Smart MCP Cloud Control Plane должен быть не “ещё одним MCP-сервером для AWS”, а **умным, безопасным и контекстно-экономным cloud-agent gateway**.

Главные продуктовые принципы:

1. Агент видит не все tools, а только релевантные.
2. Любая cloud mutation требует policy + approval.
3. IaC/cost/security/rollback должны быть частью одного workflow.
4. Audit важен не меньше, чем генерация Terraform.
5. MVP должен быть AWS-first и template-driven.
6. Дифференциация — cloud-specific intelligence + risk-aware tool routing.
7. Enterprise upside — дать AI-агентам cloud access без передачи “ключей от королевства”.
