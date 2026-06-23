# План доработки архитектуры до полного provider-agnostic режима

**Проект:** Smart MCP Cloud Control Plane  
**Дата:** 21 июня 2026  
**Статус:** architecture RFC, foundation implemented  
**Основание:** `docs/BRD_Smart_MCP_Cloud_Control_Plane_BRD.md`, `docs/PRD_Smart_MCP_Cloud_Control_Plane_PRD.md`, `docs/TRD_Smart_MCP_Cloud_Control_Plane_TRD.md`, `docs/LLM_OpenRouter_ToolCapsule_Integration_Plan_ru.md`, текущее состояние кода в `src/smart_mcp_control_plane/`

---

## 0. Статус реализации на 21 июня 2026

Реализовано в кодовой базе:

1. runtime catalog loading теперь опирается на `SMART_MCP_CATALOG_PATH` с fallback на локальный repo path;
2. `Dockerfile.backend` должен копировать `allmcps/` в runtime image как часть provider-agnostic foundation;
3. добавлены `ProviderCatalogSummary`, `ProviderCatalogService` и `ProviderCapabilityRegistry`;
4. добавлен package `provider_profiles/` с planning profiles для `aws`, `digital-ocean`, `azure`, `google-cloud`, `hetzner`, `alibaba-cloud`;
5. убраны AWS-first defaults из `LLMToolContextResult` и LLM prompt contract;
6. session-aware LLM flow теперь выбирает provider из runtime-списка доступных providers и валидирует его;
7. `IntentClassifier` работает как provider hint/fallback layer, а не как источник AWS-default;
8. `SmartToolRouter` стал provider-aware;
9. internal artifact generation использует provider profiles и формирует provider-aware Terraform/ADR output;
10. добавлен generic API endpoint `POST /api/cloud-accounts/connect` при сохранении AWS compatibility route;
11. добавлены provider-aware тесты и regression suite проходит полностью.

Нереализовано из полного roadmap:

1. полноценная capability-driven деградация по отсутствующим provider secrets/remote connectivity;
2. выделенный provider comparison intent и multicloud comparison workflow;
3. глубокая нормализация UI/UX под provider-neutral product wording во всех документах и экранах;
4. полное авто-discovery/connect всех MCP серверов по providers в production-safe режиме.

---

## 1. Цель

Доработать Smart MCP Cloud Control Plane от текущей модели **AWS-first orchestration with generic MCP catalog shell** до полностью **provider-agnostic control plane**, где:

1. cloud provider выбирается **динамически LLM** на основе запроса пользователя;
2. список доступных провайдеров и их возможностей определяется из `allmcps/`, а не из захардкоженного списка в коде;
3. routing, Tool Capsule, artifacts, cost/security review и MCP-discovery больше не зависят от AWS как от default provider;
4. Docker/runtime окружение корректно загружает каталоги всех провайдеров;
5. архитектура поддерживает постепенное добавление новых providers без переписывания orchestration-слоя.

---

## 2. Краткий диагноз текущего состояния

### 2.1. Что уже provider-agnostic

1. `allmcps/<provider>/servers.json` уже задаёт правильную multicloud-модель каталога.
2. `McpServer`, `Tool`, `ServerManager` и MCP transport layer в целом уже универсальны.
3. `load_catalog(provider=...)` поддерживает загрузку любого provider-каталога по имени директории.

### 2.2. Что сейчас ломает provider-agnostic поведение

| Проблема | Текущее место | Симптом |
|---|---|---|
| Жёсткий default provider = AWS | `services/intent_classifier.py`, `services/llm_client.py`, `services/router.py`, `services/artifact_generator.py` | Запросы смещаются в AWS-first интерпретацию |
| LLM prompt не знает доступные providers динамически | `services/llm_client.py` | Модель видит `cloud_provider = aws` как норму |
| Внутренние planning artifacts AWS-специфичны | `services/artifact_generator.py` | Terraform, ADR, cost assumptions и topology завязаны на AWS |
| Seed tools и тексты продуктового слоя AWS-центричны | `services/bootstrap.py`, `api/router.py`, `domain/models.py` | UX и API считаются AWS-specific |
| MCP catalog не доступен в runtime-контейнере | `Dockerfile.backend`, `services/catalog_loader.py` | Docker backend не видит `allmcps/` |
| Provider selection не имеет явного fallback/deterministic validation слоя | orchestration flow | Даже корректный LLM output трудно безопасно валидировать |

### 2.3. Ключевой архитектурный вывод

Система сейчас transport-agnostic и partially catalog-agnostic, но **не orchestration-agnostic**. Основной долг находится не в MCP-клиенте, а в связке:

- provider inference;
- routing hints;
- internal planning tools;
- artifact generation;
- runtime packaging.

---

## 3. Целевое состояние

### 3.1. Целевой принцип

Smart MCP должен работать по модели:

> **Provider-aware, LLM-assisted, policy-constrained multicloud orchestration plane**

Это означает:

1. LLM предлагает `cloud_provider`, `provider_confidence`, `provider_reasoning_summary`.
2. SmartMCP валидирует, что provider реально доступен в runtime через catalog.
3. Router подбирает internal и discovered tools с учётом выбранного provider.
4. Planning tools остаются общими по интерфейсу, но используют provider-specific planning profiles.
5. Tool Capsule хранит provider как часть context fingerprint и lifecycle decision.

### 3.2. Принципы архитектуры

1. **No provider hardcode in orchestrator.**
2. **Provider is data, not code path default.**
3. **Catalog availability is runtime truth.**
4. **LLM may choose, but deterministic layer must validate.**
5. **Internal tools stay generic; provider-specific logic moves into adapters/profiles.**
6. **A missing provider capability must degrade safely, not silently fall back to AWS.**

---

## 4. Целевая high-level архитектура

```mermaid
graph TD
    Client["MCP Client / UI / IDE Agent"] --> Gateway["Smart MCP Gateway"]
    Gateway --> Orchestrator["Tool Context Orchestrator"]
    Orchestrator --> LLM["LLM Provider Selector"]
    Orchestrator --> Catalog["Provider Catalog Service"]
    Orchestrator --> Policy["Policy Engine"]
    Orchestrator --> Router["Provider-aware Tool Router"]
    Router --> Capsule["Tool Capsule Manager"]

    Catalog --> MCPRegistry["allmcps/<provider>/servers.json"]
    Router --> InternalTools["Generic Internal Tools"]
    Router --> DiscoveredTools["Discovered MCP Tools"]

    InternalTools --> PlanningProfiles["Provider Planning Profiles"]
    PlanningProfiles --> ArtifactGen["Provider-aware Artifact Generator"]
    PlanningProfiles --> CostProfiles["Provider Cost Assumptions"]
    PlanningProfiles --> SecurityProfiles["Provider Security Heuristics"]

    Capsule --> Execution["Session Tool Calls"]
    Execution --> MCPServers["Connected MCP Servers by Provider"]
```

---

## 5. Архитектурные решения

### ADR-001. Provider selection must be dynamic and validated

**Decision**

`cloud_provider` больше не должен иметь default `"aws"` в orchestration contract. LLM выбирает provider из списка доступных providers, а deterministic слой валидирует выбор.

**Почему**

- hardcoded AWS ломает multicloud уже на этапе prompt interpretation;
- provider выбор должен зависеть от запроса и runtime availability;
- fallback к AWS без явного согласия пользователя создаёт ложные планы.

**Consequences**

- нужен новый validation layer для `cloud_provider`;
- нужны явные error/fallback modes: `provider_not_available`, `provider_ambiguous`, `provider_capability_gap`.

### ADR-002. Catalog path must be runtime-configurable

**Decision**

Источник truth для provider catalogs должен определяться через `SMART_MCP_CATALOG_PATH`, а Docker image обязан включать `allmcps/`.

**Почему**

- `parents[3]` работает локально, но ломается после wheel install в контейнере;
- catalog должен быть доступен одинаково в local/dev/docker/CI.

### ADR-003. Internal planning tools remain generic; provider-specific logic moves into planning profiles

**Decision**

`planning.generate_architecture`, `iac.generate_terraform`, `cost.estimate_monthly`, `security.review_plan` сохраняют generic tool names, но их реализация получает provider-specific adapters/profiles.

**Почему**

- UX и MCP surface остаются стабильными;
- расширение с AWS на DO/Azure/GCP не требует плодить новые tool names для каждого provider;
- provider-specific differences локализуются в одном слое.

### ADR-004. Provider capabilities must be explicit, not inferred only from names

**Decision**

Нужен normalized provider capability registry, который строится из каталога и/или конфигурации и определяет:

- какие providers доступны;
- какие discovery/planning/execution categories у них реально есть;
- какие internal planning profiles поддерживаются.

---

## 6. Целевая модель данных

### 6.1. Новые/изменённые понятия

#### `ProviderCatalogSummary`

Новая runtime-структура:

- `provider_id`
- `display_name`
- `catalog_present`
- `server_count`
- `available_categories`
- `supports_internal_planning_profile`
- `connection_ready`
- `missing_requirements`

#### `LLMToolContextResult`

Изменить контракт:

```json
{
  "intent": "architecture_planning",
  "workload_type": "saas_web_app",
  "cloud_provider": "digital-ocean",
  "provider_confidence": 0.91,
  "provider_reasoning_summary": "The user explicitly asks for DigitalOcean migration.",
  "risk_mode": "plan_only",
  "budget_limit_monthly": 300,
  "selected_tool_names": ["planning.generate_architecture"],
  "excluded_tool_names": [],
  "clarification_needed": false,
  "clarification_questions": [],
  "confidence": 0.84,
  "reasoning_summary": "Brief summary only"
}
```

#### `IntentClassificationResult`

Дополнить:

- `provider_confidence: float | None`
- `provider_selection_source: "llm" | "rule_based" | "fallback"`
- `provider_ambiguity_flags: list[str]`

#### `ToolCapsule`

Дополнить fingerprint и metadata:

- `provider_catalog_version` или `provider_catalog_hash`
- `provider_capabilities_snapshot`
- `update_reason` codes для provider change

---

## 7. Детальный план изменений по подсистемам

## 7.1. Runtime packaging и catalog loading

### Проблема

В Docker `allmcps/` не попадает в runtime image, а `catalog_loader.py` вычисляет `ROOT` через путь к installed package.

### Изменения

#### Файл: `Dockerfile.backend`

1. Скопировать `allmcps/` в runtime image.
2. Установить deterministic путь, например `/app/allmcps`.
3. При необходимости пробросить `SMART_MCP_CATALOG_PATH=/app/allmcps`.

#### Файл: `src/smart_mcp_control_plane/config.py`

Добавить:

- `mcp_catalog_path: str = "/app/allmcps"`
- `mcp_auto_connect_servers: bool = True`
- `mcp_fail_on_missing_catalog: bool = True`

#### Файл: `src/smart_mcp_control_plane/services/catalog_loader.py`

Изменить `CATALOG_ROOT` resolution:

1. сначала `settings.mcp_catalog_path`;
2. затем env `SMART_MCP_CATALOG_PATH`;
3. затем local-dev fallback к repo-relative path.

#### Новый файл: `src/smart_mcp_control_plane/services/provider_catalog_service.py`

Ответственность:

- перечислять всех providers из каталога;
- строить `ProviderCatalogSummary`;
- кэшировать catalog hash/version;
- отдавать `available_provider_ids()` для LLM prompt construction.

### Acceptance criteria

1. В Docker backend `GET /api/mcp-servers` возвращает providers из `allmcps/`.
2. При отсутствии каталога система явно падает на startup или помечает сервис degraded по конфигу.

---

## 7.2. Provider capability registry

### Проблема

Наличие директории `allmcps/<provider>` ещё не означает, что provider пригоден для planning/review flow.

### Изменения

#### Новый файл: `src/smart_mcp_control_plane/services/provider_capability_registry.py`

Хранит runtime-mapped capabilities:

- `supports_discovery`
- `supports_remote_mcp`
- `supports_internal_planning_profile`
- `supports_cost_profile`
- `supports_security_profile`
- `supported_workload_types`

#### Новая директория: `src/smart_mcp_control_plane/provider_profiles/`

Предлагаемая структура:

```text
provider_profiles/
  __init__.py
  base.py
  aws.py
  digital_ocean.py
  azure.py
  google_cloud.py
  hetzner.py
  alibaba_cloud.py
```

Каждый профиль описывает:

- canonical provider id;
- display name;
- Terraform/OpenTofu provider block template;
- default regions/locations if needed;
- topology primitives;
- cost assumptions;
- security review heuristics;
- supported workload patterns.

### Acceptance criteria

1. Система знает, для каких providers есть internal planning profile.
2. LLM получает только реально доступные providers для выбора.

---

## 7.3. LLM contract и provider-driven prompt construction

### Проблема

`build_tool_context_prompt()` сейчас семантически навязывает AWS.

### Изменения

#### Файл: `src/smart_mcp_control_plane/services/llm_client.py`

Изменить:

1. `LLMToolContextResult.cloud_provider: str = ""` вместо `"aws"`.
2. Добавить `provider_confidence` и `provider_reasoning_summary`.
3. `build_tool_context_prompt()` должен принимать:
   - `available_providers: list[dict]`
   - `available_tools: list[Tool]`
4. В prompt явно перечислять:
   - доступные provider ids;
   - их capability summary;
   - правило: выбрать provider только из списка;
   - правило: если запрос ambiguous, выставить `clarification_needed = true`.

Пример контракта в prompt:

```json
{
  "cloud_provider": "one of available provider ids",
  "provider_confidence": 0.91,
  "provider_reasoning_summary": "Why this provider matches the user request"
}
```

#### Файл: `src/smart_mcp_control_plane/services/openrouter_llm_client.py`

Передавать в prompt runtime-список providers и capabilities.

#### Новый helper

`validate_provider_selection(result, available_provider_ids)`:

- если provider невалиден -> `provider_not_available`;
- если provider отсутствует и ambiguity high -> clarification;
- если provider отсутствует, но rule-based detector может однозначно вывести -> fallback.

### Acceptance criteria

1. LLM больше не получает `"cloud_provider": "aws"` как default example.
2. Для запроса про DigitalOcean модель видит `digital-ocean` как допустимый canonical value.
3. Для запроса без явного provider модель может выбрать provider из доступных на основе workload.

---

## 7.4. Intent classifier как fallback, а не provider source of truth

### Проблема

`IntentClassifier` сейчас является скрытым источником AWS-first bias.

### Изменения

#### Файл: `src/smart_mcp_control_plane/services/intent_classifier.py`

1. Убрать `provider = "aws"`.
2. Изменить classifier role:
   - intent detection fallback;
   - workload type fallback;
   - mutating request detection;
   - provider keyword hints only.
3. Добавить lightweight provider keyword map:
   - `aws`
   - `digital ocean`, `digitalocean`, `do`, `droplet`, `app platform`, `spaces`, `doks`
   - `azure`
   - `gcp`, `google cloud`
   - `hetzner`
   - `alibaba`
4. Возвращать `cloud_provider=""` или hinted provider only when explicit in prompt.

### Acceptance criteria

1. Rule-based fallback больше не смещает запросы в AWS без явного сигнала.
2. Явное упоминание DO/Azure/GCP корректно отражается в fallback intent.

---

## 7.5. Provider-aware routing и Tool Capsule lifecycle

### Проблема

Router scoring завязан на `aws` keyword, а Tool Capsule lifecycle не учитывает provider capabilities как часть fingerprint.

### Изменения

#### Файл: `src/smart_mcp_control_plane/services/router.py`

1. Изменить signature `route(...)`:
   - добавить `cloud_provider: str`
   - добавить `provider_capabilities: ProviderCatalogSummary | similar`
2. Заменить hardcoded `"aws"` на runtime `cloud_provider`.
3. В scoring учитывать:
   - `tool.provider == cloud_provider`
   - `tool.tags` containing provider-specific tags;
   - internal generic tools with provider profile support.
4. В hidden tools добавлять reason code для provider mismatch, если нужно.

#### Файл: `src/smart_mcp_control_plane/services/control_plane.py`

Изменить `create_capsule_from_intent(...)`:

1. provider и provider capabilities входят в `context_fingerprint`.
2. provider change всегда вызывает rebuild capsule.
3. catalog hash change может вызывать rebuild capsule.

#### Файл: `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`

1. После LLM ответа получать validated provider.
2. Использовать provider-aware candidate tools.
3. При `provider_capability_gap` возвращать clarification или reduced-scope capsule.

### Acceptance criteria

1. Для одинакового workload, но разного provider, router выбирает разные tool sets.
2. Смена provider между запросами в одной сессии создаёт новую capsule version.

---

## 7.6. Internal planning tools и provider profiles

### Проблема

Internal tools generic по имени, но их содержимое AWS-specific.

### Изменения

#### Файл: `src/smart_mcp_control_plane/services/artifact_generator.py`

Refactor:

1. Получать provider profile по `intent.cloud_provider`.
2. Делегировать:
   - Terraform provider block
   - topology nodes
   - cost assumptions
   - security default heuristics
3. Заменить текст `Selected AWS-first ...` на provider-aware summary.

#### Новый интерфейс: `ProviderPlanningProfile`

Методы:

- `terraform_for(intent)`
- `cost_for(intent)`
- `security_for(intent, prompt)`
- `adr_for(intent, cost, findings)`
- `diagram_spec_for(intent)`

#### Seed internal tools остаются generic

Не плодить:

- `aws.generate_architecture`
- `do.generate_architecture`

Оставить:

- `planning.generate_architecture`
- `iac.generate_terraform`
- `cost.estimate_monthly`
- `security.review_plan`

но их backend execution должен зависеть от provider profile.

### Acceptance criteria

1. Один и тот же internal tool генерирует provider-aware output.
2. Terraform block и ADR summary больше не содержат AWS-first wording, если provider другой.

---

## 7.7. Seed tools, API и domain models

### Проблема

Seed layer и onboarding API семантически AWS-specific.

### Изменения

#### Файл: `src/smart_mcp_control_plane/services/bootstrap.py`

1. Переписать descriptions internal tools в provider-neutral wording.
2. Tags internal tools: убрать обязательный `aws`, добавить generic tags plus provider capability affinity at runtime.
3. Добавить auto-connect/discover phase для всех enabled providers.

#### Файл: `src/smart_mcp_control_plane/domain/models.py`

1. `CloudAccount.provider` больше не должен default-иться на `aws`.
2. `Tool.provider` остаётся строкой, но internal tools могут использовать `provider="internal"` и capability binding.

#### Файл: `src/smart_mcp_control_plane/api/router.py`

1. Ввести generic cloud account endpoint:
   - `POST /api/cloud-accounts/connect`
2. Старый `/api/cloud-accounts/aws/connect` оставить как compatibility alias.
3. Payload должен содержать `provider`.

### Acceptance criteria

1. Новый API позволяет подключать cloud accounts не только для AWS.
2. UI/backend texts больше не предполагают AWS как default cloud.

---

## 7.8. MCP server discovery и provider onboarding

### Проблема

`build_app_state()` грузит catalog entries, но runtime provider availability не поднимается в нормализованную модель выбора.

### Изменения

#### Файл: `src/smart_mcp_control_plane/services/bootstrap.py`

1. Загружать **все** providers из `allmcps/` по умолчанию, если не задан explicit allowlist.
2. После загрузки catalogs:
   - optionally connect/discover tools for each provider;
   - строить normalized capability summaries.

#### Файл: `src/smart_mcp_control_plane/services/server_manager.py`

1. Разделить AWS-specific env resolver на generic secret/header resolution.
2. Ввести provider-specific resolvers:
   - AWS credentials
   - DigitalOcean token/header
   - Azure/GCP/Hetzner/Alibaba placeholders
3. Не держать generic helper с названием `_resolve_aws_env`, если он работает шире.

### Acceptance criteria

1. Enabled providers реально загружаются и видны в runtime summary.
2. Missing provider secrets помечаются как capability gaps, а не silently ignored.

---

## 7.9. Тесты и верификация

### Unit tests

Добавить/обновить:

1. `tests/test_llm_tool_context.py`
   - provider selected from available providers
   - invalid provider rejected
   - ambiguous provider triggers clarification
2. `tests/test_api.py`
   - generic cloud account connect flow
3. `tests/test_catalog_loader.py`
   - runtime catalog path works from env
4. `tests/test_router_provider_aware.py`
   - routing differs per provider
5. `tests/test_artifact_generator_provider_profiles.py`
   - Terraform/ADR/cost differ per provider profile

### Integration tests

1. Docker container sees `allmcps/`.
2. `GET /api/mcp-servers` shows providers from catalog.
3. `getMoreContext` for DigitalOcean returns `cloud_provider=digital-ocean` in capsule intent.
4. Generated Terraform for DO is not AWS provider block.

### Evaluation tests

Нужен provider selection benchmark:

- explicit provider requests
- implicit provider by workload
- ambiguous multicloud requests
- unsupported/unavailable provider requests

---

## 8. Фазовый roadmap

### Phase 0. Architecture alignment

1. Зафиксировать canonical provider ids:
   - `aws`
   - `digital-ocean`
   - `azure`
   - `google-cloud`
   - `hetzner`
   - `alibaba-cloud`
2. Зафиксировать provider capability model.
3. Утвердить generic internal tool naming.

### Phase 1. Runtime/catalog foundation

1. Починить Docker packaging `allmcps/`.
2. Ввести `SMART_MCP_CATALOG_PATH`.
3. Добавить `ProviderCatalogService`.

### Phase 2. LLM/provider contract refactor

1. Убрать defaults `cloud_provider = aws`.
2. Передавать available providers в prompt.
3. Добавить provider validation layer.

### Phase 3. Provider-aware routing and capsule lifecycle

1. Refactor `IntentClassifier` to fallback-only.
2. Refactor `SmartToolRouter` to use selected provider.
3. Provider becomes part of capsule fingerprint.

### Phase 4. Internal planning profile abstraction

1. Ввести `provider_profiles/`.
2. Перенести AWS-specific planning logic в `provider_profiles/aws.py`.
3. Добавить DigitalOcean profile first.
4. Затем Azure/GCP/Hetzner/Alibaba profiles.

### Phase 5. API and UX normalization

1. Generic cloud account connect API.
2. Provider-neutral tool descriptions.
3. UI shows selected provider explicitly and why it was chosen.

### Phase 6. Rollout and compatibility

1. Сохранить backward-compatible aliases для AWS endpoints.
2. Добавить feature flag `SMART_MCP_PROVIDER_AGNOSTIC_MODE` на время миграции.
3. Прогнать regression suite и provider benchmark.

---

## 9. File-by-file план изменений

| Файл | Изменение |
|---|---|
| `Dockerfile.backend` | Копировать `allmcps/` в runtime image |
| `src/smart_mcp_control_plane/config.py` | `mcp_catalog_path`, auto-connect, strict catalog behavior |
| `src/smart_mcp_control_plane/services/catalog_loader.py` | env-configurable catalog root, remove repo-only assumption |
| `src/smart_mcp_control_plane/services/llm_client.py` | убрать AWS default, добавить provider metadata в contract |
| `src/smart_mcp_control_plane/services/openrouter_llm_client.py` | передавать available providers/capabilities в prompt |
| `src/smart_mcp_control_plane/services/intent_classifier.py` | убрать `provider = aws`, сделать fallback-only |
| `src/smart_mcp_control_plane/services/router.py` | provider-aware scoring |
| `src/smart_mcp_control_plane/services/tool_context_orchestrator.py` | provider validation + provider-aware candidate tool selection |
| `src/smart_mcp_control_plane/services/control_plane.py` | provider-aware capsule fingerprint and lifecycle |
| `src/smart_mcp_control_plane/services/bootstrap.py` | provider-neutral seed text + capability bootstrap |
| `src/smart_mcp_control_plane/services/server_manager.py` | generic env/header resolution instead of AWS-named helper |
| `src/smart_mcp_control_plane/services/artifact_generator.py` | refactor to provider profiles |
| `src/smart_mcp_control_plane/domain/models.py` | убрать AWS defaults в domain models |
| `src/smart_mcp_control_plane/api/router.py` | generic cloud account connect endpoint |
| `tests/*` | provider-aware unit/integration/eval coverage |

### Новые файлы

| Файл | Назначение |
|---|---|
| `src/smart_mcp_control_plane/services/provider_catalog_service.py` | runtime inventory of providers |
| `src/smart_mcp_control_plane/services/provider_capability_registry.py` | normalized capability model |
| `src/smart_mcp_control_plane/provider_profiles/base.py` | profile protocol/interface |
| `src/smart_mcp_control_plane/provider_profiles/aws.py` | AWS planning profile |
| `src/smart_mcp_control_plane/provider_profiles/digital_ocean.py` | DigitalOcean planning profile |
| `src/smart_mcp_control_plane/provider_profiles/azure.py` | Azure planning profile |
| `src/smart_mcp_control_plane/provider_profiles/google_cloud.py` | GCP planning profile |
| `src/smart_mcp_control_plane/provider_profiles/hetzner.py` | Hetzner planning profile |
| `src/smart_mcp_control_plane/provider_profiles/alibaba_cloud.py` | Alibaba Cloud planning profile |

---

## 10. Rollout strategy

### Stage 1. Safe dual-mode rollout

Ввести feature flag:

- `SMART_MCP_PROVIDER_SELECTION_MODE=aws_first|provider_agnostic`

Default в dev/staging: `provider_agnostic`  
Default в production до завершения migration: configurable.

### Stage 2. Catalog/runtime validation

Проверить в CI:

1. локальный запуск;
2. Docker image;
3. startup with missing catalog;
4. startup with incomplete provider secrets.

### Stage 3. LLM evaluation gate

Не включать provider-agnostic mode по умолчанию без benchmark:

- provider precision on explicit prompts;
- provider precision on implicit prompts;
- clarification rate on ambiguous prompts;
- zero silent fallback to AWS when provider != AWS or unavailable.

### Stage 4. Backward compatibility cleanup

После стабилизации:

1. deprecated AWS-only wording удалить из UI/docs/code;
2. `connect_aws_account` оставить alias или удалить по API versioning policy.

---

## 11. Acceptance criteria

Архитектура считается доведённой до provider-agnostic baseline, когда:

1. **Backend runtime** видит все providers из `allmcps/` и в local, и в Docker.
2. **LLM contract** не содержит AWS как implicit default.
3. **Provider selection** происходит из runtime-списка доступных providers.
4. **Router** использует выбранный provider при scoring tools.
5. **Tool Capsule** rebuild-ится при provider change.
6. **Internal planning tools** генерируют provider-aware outputs.
7. **No silent AWS fallback** occurs when user asked for another provider.
8. **API and UI wording** становятся provider-neutral, за исключением explicit AWS compatibility endpoints.
9. **Regression suite** подтверждает, что AWS flows не сломаны, а DO/Azure/GCP flows корректно поддерживаются на уровне orchestration.

---

## 12. Риски и открытые вопросы

### Риски

1. **Provider parity risk**  
   Внутренние planning profiles будут неравномерно зрелыми. Нужен capability-aware degradation.

2. **LLM provider selection drift**  
   Без evaluation suite модель может выбирать модный provider вместо реально подходящего.

3. **Catalog truth vs actual runtime connectivity**  
   Наличие server entry не гарантирует, что provider реально callable без токенов/секретов.

4. **Provider naming inconsistency**  
   Нужны canonical IDs и alias normalization.

### Открытые вопросы

1. Должен ли implicit provider selection быть разрешён для production, если user не назвал provider явно?
2. Нужно ли разделять `provider selected by user` и `provider recommended by system`?
3. Нужно ли хранить provider comparison candidates, если LLM рассматривает несколько вариантов?
4. На каком этапе включать multicloud comparison как first-class intent, а не как extension of architecture planning?

---

## 13. Рекомендуемый следующий deliverable

После утверждения этого плана рекомендуется создать второй документ:

- **TRD addendum** с точными data contracts, enums, API schema changes и verification matrix;

и затем разбить реализацию на 3 инженерных пакета:

1. **Runtime/catalog foundation**
2. **LLM/provider contract refactor**
3. **Provider profiles + planning abstraction**

---

## 14. Краткий итог

Полный переход к provider-agnostic режиму требует не только убрать AWS-default из LLM prompt, но и перестроить 5 слоёв системы:

1. runtime catalog loading;
2. provider capability model;
3. LLM provider selection contract;
4. provider-aware routing and capsule lifecycle;
5. provider-specific planning profiles за generic internal tool interface.

Это эволюционный, а не революционный рефакторинг: нижний MCP transport слой можно сохранить почти без изменений, а основной рефакторинг сосредоточить в orchestration, planning и runtime packaging.
