# План изменений: полностью динамический доступ к MCP-инструментам с явным подтверждением опасных действий

Дата: 2026-06-23

## 1. Цель

Сделать доступ к MCP-инструментам полностью динамическим: Smart MCP должен подбирать, подключать, отображать и вызывать инструменты на основе промпта пользователя или агента, а не только на основе заранее созданного статического Tool Capsule.

При этом потенциально опасные инструменты не должны исполняться автоматически. Для них Smart MCP должен создавать явный confirmation gate: пользователь или авторизованный агент должен явно подтвердить конкретный tool call, его аргументы, риск и область воздействия до выполнения.

## 2. Текущее состояние

Сейчас система уже имеет основу для динамического доступа:

- `Tool Capsule` создается per-session и хранит `selected_tool_ids`, `hidden_tools`, `policy_mode`, `risk_boundaries`, intent и TTL.
- `getMoreContext` запускает LLM-assisted подбор tools для текущей сессии.
- `PolicyEngine` фильтрует tools перед попаданием в capsule.
- MCP server catalog загружается из `allmcps/*/servers.json`.
- Discovered MCP tools добавляются в `store.tool_registry` после подключения MCP server.
- `capsule.list_tools` и `capsule.call_tool` работают как fallback для клиентов, которые не обновляют MCP tool registry динамически.

Ключевые файлы текущей реализации:

- `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`
- `src/smart_mcp_control_plane/services/control_plane.py`
- `src/smart_mcp_control_plane/services/policy.py`
- `src/smart_mcp_control_plane/services/router.py`
- `src/smart_mcp_control_plane/services/server_manager.py`
- `src/smart_mcp_control_plane/services/mcp_client.py`
- `src/smart_mcp_control_plane/api/router.py`
- `src/smart_mcp_control_plane/api/mcp_http_handler.py`
- `src/smart_mcp_control_plane/domain/models.py`
- `src/smart_mcp_control_plane/services/store.py`

Основные ограничения текущей реализации:

- `getMoreContext` выбирает tools только из уже известного `store.tool_registry`.
- MCP discovery не встроен в контекстный pipeline подбора tools.
- `PolicyEngine` всегда скрывает `ToolMutability.mutate`, вместо того чтобы делать `confirmation_required` или `approval_required`.
- `PolicyDecisionType.approval_required` уже есть в модели, но практически не используется как enforcement state.
- `ApprovalRequest` является governance-only записью и не дает execution grant.
- Нет сущности confirmation request для конкретного dangerous tool call.
- Нет одноразового confirmation token, привязанного к session/capsule/tool/arguments hash.
- Risk inference для discovered MCP tools основан на ключевых словах в name/description и может ошибаться.
- Нет полноценного dynamic `tools/list_changed` поведения для MCP-клиентов.

## 3. Целевое поведение

### 3.1. Динамический доступ по промпту

Пользователь или агент отправляет задачу, например:

```text
Найди все S3 buckets и подготовь план удаления публичных test buckets.
```

Smart MCP должен:

1. Определить intent, provider candidates, resource domain и risk intent.
2. Подключить или обнаружить релевантные MCP servers on demand.
3. Получить live список MCP tools из релевантных servers.
4. Нормализовать tool metadata: provider, server, category, mutability, risk level, required permissions, schema, destructive flags.
5. Передать LLM только нормализованный список допустимых кандидатов.
6. Создать session Tool Capsule с allowed tools и gated tools.
7. Вернуть клиенту динамический список инструментов, соответствующий текущему промпту.

### 3.2. Безопасный вызов опасных инструментов

Если пользователь или агент вызывает dangerous tool, например `aws.apply_terraform`, `delete_bucket`, `terminate_instance`, `update_iam_policy`, Smart MCP должен:

1. Не выполнять tool сразу.
2. Создать `ToolConfirmationRequest`.
3. Вернуть `ToolOutput` со статусом `confirmation_required`.
4. Показать понятный preview:
   - tool name;
   - provider;
   - MCP server;
   - normalized risk level;
   - mutability;
   - аргументы;
   - arguments hash;
   - affected resources, если можно определить;
   - потенциальные последствия;
   - срок действия confirmation request.
5. Дождаться явного подтверждения от пользователя или авторизованного агента.
6. Проверить, что confirmation относится к тому же session/capsule/tool/arguments hash.
7. Выполнить tool только один раз.
8. Записать audit trail до и после выполнения.

### 3.3. Разделение confirmation и approval

Нужно различать два механизма:

- `confirmation` — явное подтверждение конкретного tool call с конкретными аргументами.
- `approval` — более тяжелый governance/workflow gate для high-risk действий, production окружений, budget impact, IAM/security impact или организационных правил.

Пример:

- `cost.estimate_monthly` — allowed.
- `terraform.plan` — allowed или confirmation для больших изменений.
- `terraform.apply` в dev workspace — confirmation required.
- `terraform.apply` в production workspace — approval required + confirmation required.
- `delete_resource`, `update_iam_policy`, `rotate_secrets`, `terminate_instance` — approval required + confirmation required.

## 4. Архитектурная модель

Целевой pipeline:

```text
Prompt / Agent Task
  -> Intent and Provider Classification
  -> Dynamic MCP Server Candidate Selection
  -> On-demand MCP Connect and Tools Discovery
  -> Tool Metadata Normalization and Risk Scoring
  -> LLM-assisted Tool Selection
  -> Deterministic Policy Evaluation
  -> Session Tool Capsule Refresh
  -> Dynamic tools/list response or tools/list_changed notification
  -> Tool Call
  -> Confirmation / Approval Gate if required
  -> MCP Tool Execution
  -> Audit and Result
```

## 5. Изменения в domain models

### 5.1. Расширить `PolicyDecisionType`

Файл: `src/smart_mcp_control_plane/domain/models.py`

Текущие значения:

```python
allowed
hidden
blocked
approval_required
```

Добавить:

```python
confirmation_required
```

Рекомендуемая семантика:

- `allowed` — можно вызывать без дополнительного подтверждения.
- `confirmation_required` — tool можно показать и выбрать, но конкретный вызов требует explicit confirmation.
- `approval_required` — tool требует governance approval до execution grant.
- `blocked` — tool запрещен политикой workspace/org.
- `hidden` — tool не должен быть видим LLM/agent в данном контексте.

### 5.2. Добавить `ToolExecutionRisk` или расширить metadata `Tool`

Файл: `src/smart_mcp_control_plane/domain/models.py`

Добавить поля к `Tool` или создать отдельную модель `ToolRiskMetadata`:

```python
class ToolRiskMetadata(BaseModel):
    destructive: bool = False
    idempotent: bool | None = None
    external_side_effects: bool = False
    writes_data: bool = False
    deletes_data: bool = False
    changes_iam: bool = False
    changes_network: bool = False
    changes_billing: bool = False
    touches_production: bool = False
    requires_confirmation: bool = False
    requires_approval: bool = False
    risk_reason: str = ""
```

Минимальный вариант для первого этапа: не менять `Tool`, а хранить metadata в `ToolCapsule` или отдельном registry map. Более чистый вариант: добавить `risk_metadata` в `Tool`.

### 5.3. Добавить `GatedTool` или расширить `HiddenTool`

Сейчас `hidden_tools` хранит инструменты, не попавшие в capsule из-за policy.

Для динамического доступа нужны отдельные категории:

```python
class GatedTool(BaseModel):
    tool_id: str
    name: str
    decision: PolicyDecisionType
    reason_code: str
    human_reason: str
    risk_level: ToolRiskLevel
    required_confirmation: bool = False
    required_approval: bool = False
```

Рекомендуемая эволюция `ToolCapsule`:

```python
selected_tool_ids: list[str]
gated_tools: list[GatedTool]
hidden_tools: list[HiddenTool]
blocked_tools: list[GatedTool]
```

Для обратной совместимости на первом этапе можно оставить `hidden_tools`, но добавить `gated_tools` как новое поле с default factory.

### 5.4. Добавить `ToolConfirmationRequest`

Файл: `src/smart_mcp_control_plane/domain/models.py`

```python
class ToolConfirmationStatus(str, Enum):
    pending = "pending"
    confirmed = "confirmed"
    rejected = "rejected"
    expired = "expired"
    used = "used"


class ConfirmationActorType(str, Enum):
    user = "user"
    agent = "agent"


class ToolConfirmationRequest(BaseEntity):
    organization_id: str
    workspace_id: str
    session_id: str
    capsule_id: str
    requester_user_id: str | None = None
    requester_agent_id: str | None = None
    confirmer_type: ConfirmationActorType | None = None
    confirmer_id: str | None = None
    tool_id: str
    tool_name: str
    provider: str
    server_id: str | None = None
    risk_level: ToolRiskLevel
    decision: PolicyDecisionType
    reason_code: str
    human_reason: str
    arguments: dict[str, Any]
    arguments_hash: str
    preview: dict[str, Any] = Field(default_factory=dict)
    status: ToolConfirmationStatus = ToolConfirmationStatus.pending
    confirmation_token_hash: str | None = None
    expires_at: datetime
    confirmed_at: datetime | None = None
    used_at: datetime | None = None
```

Важно: confirmation token хранить только в виде hash, не plaintext.

### 5.5. Расширить audit event types

Файл: `src/smart_mcp_control_plane/domain/models.py`

Добавить:

```python
tool_confirmation_requested
tool_confirmation_confirmed
tool_confirmation_rejected
tool_confirmation_expired
tool_confirmation_used
tool_execution_blocked
tool_execution_started
tool_execution_completed
tool_execution_failed
mcp_discovery_started
mcp_discovery_completed
mcp_discovery_failed
```

## 6. Изменения в store и persistence

Файл: `src/smart_mcp_control_plane/services/store.py`

Добавить:

```python
tool_confirmations: dict[str, ToolConfirmationRequest] = field(default_factory=dict)
tool_risk_overrides: dict[str, ToolRiskMetadata] = field(default_factory=dict)
dynamic_discovery_cache: dict[str, DynamicDiscoverySnapshot] = field(default_factory=dict)
```

На MVP этапе можно оставить in-memory, но план должен учитывать переход в PostgreSQL/MongoDB:

- confirmations должны переживать restart в production;
- audit events должны быть durable;
- discovery cache должен иметь TTL;
- confirmation token должен быть одноразовым и храниться безопасно.

## 7. Динамический discovery pipeline

### 7.1. Добавить сервис `DynamicToolDiscoveryService`

Новый файл:

```text
src/smart_mcp_control_plane/services/dynamic_tool_discovery.py
```

Ответственность:

- выбрать provider candidates по intent и prompt;
- выбрать MCP server candidates по provider, catalog categories, tags и available capabilities;
- подключить релевантные servers on demand;
- вызвать `ServerManager.discover_tools(server)`;
- добавить discovered tools в `store.tool_registry`;
- применить normalization и risk scoring;
- вернуть список candidate tools для LLM/router.

Публичный метод:

```python
class DynamicToolDiscoveryService:
    def discover_for_task(
        self,
        *,
        session_id: str,
        task_description: str,
        fallback_intent: IntentClassificationResult,
    ) -> DynamicDiscoveryResult:
        ...
```

### 7.2. Интеграция в `ToolContextOrchestrator`

Файл: `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`

Сейчас:

```python
available_tools=list(self.store.tool_registry.values())
```

Нужно:

```python
discovery = self.dynamic_tool_discovery.discover_for_task(...)
available_tools = discovery.candidate_tools
```

Новый порядок в `complete_context_request`:

1. Сохранить task description.
2. Получить fallback intent через rule-based classifier.
3. Выполнить dynamic discovery.
4. Передать LLM provider summaries и dynamically discovered candidate tools.
5. Получить LLM selection.
6. Пропустить кандидатов через policy/router.
7. Создать capsule с allowed и gated tools.

### 7.3. Discovery scope

Discovery должен быть ограничен:

- provider candidates из prompt;
- enabled providers из `ProviderCatalogService`;
- workspace policy;
- max servers per request;
- timeout per server;
- total discovery timeout;
- cache TTL.

Рекомендуемые настройки в `config.py`:

```python
dynamic_tool_discovery_enabled: bool = True
dynamic_tool_discovery_max_servers: int = 5
dynamic_tool_discovery_timeout_seconds: int = 10
dynamic_tool_discovery_cache_ttl_seconds: int = 300
dynamic_tool_discovery_include_mutating_tools: bool = True
```

## 8. Нормализация MCP tools и risk scoring

### 8.1. Проблема текущего подхода

Файл: `src/smart_mcp_control_plane/services/server_manager.py`

Сейчас `_infer_risk_level` и `_infer_mutability` используют keyword heuristics:

- `delete`, `remove`, `destroy`, `terminate`, `kill` -> L5/mutate;
- `apply`, `deploy`, `create`, `update`, `write`, `modify`, `put`, `post` -> L4/mutate;
- `generate`, `plan`, `dry_run`, `validate`, `review`, `analyze` -> L2/plan.

Это нужно сохранить как fallback, но не как единственный источник истины.

### 8.2. Добавить `ToolRiskClassifier`

Новый файл:

```text
src/smart_mcp_control_plane/services/tool_risk_classifier.py
```

Источники risk metadata:

1. Catalog overrides из `allmcps/<provider>/servers.json` или отдельного `risk-overrides.json`.
2. Provider-specific rules.
3. Tool name и description heuristics.
4. Input schema analysis.
5. LLM-assisted classification только как advisory, не как final authority.
6. Org/workspace policy overrides.

Результат:

```python
class ToolRiskClassification(BaseModel):
    risk_level: ToolRiskLevel
    mutability: ToolMutability
    requires_confirmation: bool
    requires_approval: bool
    reason_code: str
    human_reason: str
    confidence: float
    evidence: list[str]
```

### 8.3. Risk categories

Рекомендуемые правила по умолчанию:

- `L0/L1 read` -> allowed.
- `L2 plan` -> allowed.
- `L3 write but reversible` -> confirmation required.
- `L4 mutating infrastructure/data/IAM/network` -> approval required or confirmation required based on workspace policy.
- `L5 destructive/irreversible/production/IAM/security` -> approval required + confirmation required.

### 8.4. Tool namespacing

Нужно устранить риск collision по `tool.name`.

Сейчас discovered tool id строится как:

```python
id=f"{server.mcp_server_key}.{name}"
```

Но call часто идет по `tool.name`.

Целевое поведение:

- internally execute by `tool_id`, not only `tool.name`;
- expose display name separately;
- for MCP clients support stable namespaced name, for example `aws.ec2.describe_instances`;
- keep compatibility resolver for old names.

## 9. Изменения в PolicyEngine

Файл: `src/smart_mcp_control_plane/services/policy.py`

### 9.1. Текущее поведение

Сейчас:

```python
if tool.mutability == ToolMutability.mutate:
    return hidden
```

Это безопасно, но не позволяет controlled execution.

### 9.2. Целевое поведение

Новая политика:

```text
disabled/deprecated -> blocked
workspace read_only + non-read -> blocked
org denylist -> hidden or blocked
tool risk L0-L2 and read/plan -> allowed
tool risk L3 or mutability mutate -> confirmation_required
tool risk L4/L5 -> approval_required or confirmation_required depending on policy
production destructive/IAM/network/billing -> approval_required + confirmation_required
```

### 9.3. Пример новой логики

```python
if tool.status.value != "active":
    return blocked("tool_disabled")

if workspace.policy_mode == PolicyMode.read_only and tool.mutability != ToolMutability.read:
    return blocked("workspace_read_only")

if tool.id in workspace_policy.hidden_tool_ids:
    return hidden("tool_hidden_by_policy")

if risk.requires_approval:
    return approval_required("approval_required_for_high_risk_tool")

if risk.requires_confirmation:
    return confirmation_required("confirmation_required_for_mutating_tool")

return allowed("allowed_by_policy")
```

### 9.4. Важное правило

LLM или агент никогда не должен сам повышать доступ. LLM может предложить tool, но final decision всегда делает deterministic policy.

## 10. Tool Capsule v2

Файл: `src/smart_mcp_control_plane/services/control_plane.py`

### 10.1. Новый состав capsule

`ToolCapsule` должен стать не только allowlist, но и session-scoped access manifest:

```text
allowed tools
gated tools requiring confirmation
approval-required tools
hidden tools
blocked tools
risk boundaries
provider discovery snapshot
policy evaluation snapshot
```

### 10.2. Видимость dangerous tools

Опасные tools можно показывать агенту, но с явным metadata:

```json
{
  "name": "aws.apply_terraform",
  "provider": "aws",
  "category": "execution",
  "riskLevel": "L5",
  "policyDecision": "approval_required",
  "requiresConfirmation": true,
  "requiresApproval": true,
  "description": "Apply Terraform changes to AWS. Requires explicit approval and confirmation."
}
```

Если MCP client не поддерживает custom metadata, в description нужно явно добавить:

```text
Requires explicit Smart MCP confirmation before execution.
```

## 11. Confirmation flow

### 11.1. Новый service `ToolConfirmationService`

Новый файл:

```text
src/smart_mcp_control_plane/services/tool_confirmation.py
```

Ответственность:

- создать confirmation request;
- посчитать stable arguments hash;
- сформировать preview;
- сгенерировать one-time confirmation token;
- подтвердить или отклонить request;
- проверить token перед execution;
- пометить token used.

### 11.2. Stable arguments hash

Хеш должен считаться от canonical JSON:

```python
canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":"))
arguments_hash = sha256(canonical.encode()).hexdigest()
```

Confirmation должен быть действителен только для того же `arguments_hash`.

### 11.3. Первый вызов dangerous tool

Псевдопоток:

```text
agent calls dangerous tool
  -> ControlPlaneService.call_tool
  -> policy says confirmation_required or approval_required
  -> create ToolConfirmationRequest
  -> return ToolOutput(status="confirmation_required")
```

Пример ответа:

```json
{
  "status": "confirmation_required",
  "summary": "Tool call requires explicit confirmation before execution.",
  "data": {
    "confirmationId": "...",
    "toolName": "aws.apply_terraform",
    "riskLevel": "L5",
    "argumentsHash": "...",
    "expiresAt": "...",
    "preview": {
      "action": "Apply Terraform changes",
      "provider": "aws",
      "affectedResources": [],
      "possibleImpact": "May create, update or delete cloud resources."
    },
    "nextTool": "smartmcp.confirm_tool_call"
  },
  "policy_decision": "confirmation_required"
}
```

### 11.4. Confirmation tool

Добавить session-control tool:

```text
smartmcp.confirm_tool_call
```

Input schema:

```json
{
  "type": "object",
  "required": ["confirmation_id", "decision"],
  "properties": {
    "confirmation_id": {"type": "string"},
    "decision": {"type": "string", "enum": ["confirm", "reject"]},
    "confirmation_phrase": {"type": "string"},
    "actor_type": {"type": "string", "enum": ["user", "agent"]},
    "actor_id": {"type": "string"}
  }
}
```

Для L4/L5 можно требовать phrase:

```text
CONFIRM <tool_name> <short_hash>
```

### 11.5. Второй вызов dangerous tool

Варианты:

1. Агент повторяет original tool call и передает `confirmation_id`/`confirmation_token` в arguments metadata.
2. Агент вызывает `smartmcp.execute_confirmed_tool_call` с `confirmation_id`.
3. Smart MCP после `confirm_tool_call` сам выполняет pending call.

Рекомендуемый MVP-вариант: `confirm_tool_call` только подтверждает, затем агент повторяет original call с `confirmation_id`. Это проще аудировать и меньше магии.

Целевой production-вариант: `confirm_tool_call` может опционально выполнить pending call, если request содержит immutable arguments snapshot и actor имеет право подтверждения.

### 11.6. One-time use

После успешного выполнения:

- status -> `used`;
- `used_at` заполнен;
- повторное использование confirmation forbidden;
- audit event `tool_confirmation_used`.

## 12. Approval flow

### 12.1. Расширить `ApprovalRequest`

Файл: `src/smart_mcp_control_plane/domain/models.py`

Сейчас approval не является grant. Нужно добавить:

```python
approved_at: datetime | None
approved_by_user_id: str | None
rejected_at: datetime | None
rejected_by_user_id: str | None
expires_at: datetime | None
grant_scope: dict[str, Any]
bound_tool_id: str | None
bound_arguments_hash: str | None
```

### 12.2. Добавить approve/reject endpoints

Файл: `src/smart_mcp_control_plane/api/router.py`

Новые endpoints:

```text
POST /api/approvals/{approval_id}/approve
POST /api/approvals/{approval_id}/reject
GET /api/approvals/{approval_id}
GET /api/approvals?status=pending_review
```

### 12.3. Enforcement

`ControlPlaneService.call_tool` должен проверять:

- если decision = `approval_required`, существует ли active approved grant;
- grant scope совпадает с workspace/session/capsule/tool/arguments hash;
- approval не истек;
- approval не был отозван;
- для L5 после approval все равно требуется confirmation.

## 13. Agent confirmation model

Пользователь просит подтверждение от пользователя или его агентов. Это требует явной модели доверия.

### 13.1. Добавить agent confirmation policy

Минимальная модель:

```python
class AgentConfirmationPolicy(BaseModel):
    agent_id: str
    can_confirm_tools: bool = False
    max_confirmable_risk_level: ToolRiskLevel = ToolRiskLevel.l2
    allowed_tool_categories: list[str] = Field(default_factory=list)
    denied_tool_categories: list[str] = Field(default_factory=list)
    require_human_for_l4_l5: bool = True
```

### 13.2. Правила по умолчанию

- Агент может запрашивать опасный tool call.
- Агент не может подтверждать L4/L5 без human delegation.
- Агент может подтверждать L3 только если workspace policy явно разрешает.
- Human user может подтверждать в рамках своей роли.
- Production destructive actions требуют human approval.

### 13.3. Явность подтверждения

Confirmation от агента считается явным только если:

- агент вызывает dedicated confirmation tool;
- передает `confirmation_id`;
- передает `decision=confirm`;
- передает actor identity;
- проходит policy check;
- confirmation записывается в audit.

## 14. API изменения

### 14.1. REST endpoints для confirmations

Файл: `src/smart_mcp_control_plane/api/router.py`

Добавить:

```text
GET /api/tool-confirmations
GET /api/tool-confirmations/{confirmation_id}
POST /api/tool-confirmations/{confirmation_id}/confirm
POST /api/tool-confirmations/{confirmation_id}/reject
```

### 14.2. Session MCP endpoints

Расширить:

```text
GET /mcp/sessions/{session_id}/tools/list
POST /mcp/sessions/{session_id}/tools/call
```

Нужно добавить поддержку:

- `smartmcp.confirm_tool_call`;
- `smartmcp.reject_tool_call` или `decision=reject`;
- `capsule.list_gated_tools` как optional helper;
- возврат gated tools metadata.

### 14.3. MCP HTTP JSON-RPC handler

Файл: `src/smart_mcp_control_plane/api/mcp_http_handler.py`

Изменения:

- при `tools/list` возвращать current capsule tools + session-control tools;
- после `getMoreContext` учитывать динамически discovered tools;
- для dangerous tool call возвращать structured confirmation-required result;
- поддержать `notifications/tools/list_changed`, если клиент объявил capability;
- сохранить fallback через `capsule.call_tool` для клиентов без dynamic list refresh.

## 15. LLM prompt изменения

Файл: `src/smart_mcp_control_plane/services/llm_client.py`

Текущий prompt говорит:

```text
You may suggest tools, but SmartMCP will enforce policy.
Never suggest direct apply unless the user explicitly asks.
```

Нужно обновить contract:

- LLM может выбирать dangerous tools, если user task явно требует mutating action.
- LLM должен маркировать expected risk.
- LLM не должен утверждать, что dangerous tool выполнен без confirmation.
- LLM должен предпочитать read/plan tools перед mutate tools.
- LLM должен возвращать rationale без chain-of-thought.

Добавить поля в `LLMToolContextResult`:

```python
requested_dangerous_tools: list[str] = Field(default_factory=list)
requires_user_confirmation: bool = False
tool_selection_reason_codes: dict[str, str] = Field(default_factory=dict)
```

Важно: эти поля advisory. Final gate делает policy.

## 16. ControlPlaneService изменения

Файл: `src/smart_mcp_control_plane/services/control_plane.py`

### 16.1. `call_tool` должен переоценивать policy at call time

Даже если tool попал в capsule, перед execution нужно повторно проверить:

- capsule не expired;
- workspace balance;
- current workspace policy;
- tool status;
- risk metadata;
- confirmation/approval state;
- arguments hash.

### 16.2. Новый internal flow

```python
def call_tool(capsule_id, tool_name, arguments):
    capsule = require_capsule(capsule_id)
    tool = resolve_tool_from_capsule_or_gated(capsule, tool_name)
    decision = policy.evaluate(workspace, tool, arguments=arguments, capsule=capsule)

    if decision == blocked:
        audit_blocked()
        raise forbidden(...)

    if decision == approval_required and not approval_grant_exists(...):
        return create_or_return_approval_required_output(...)

    if decision == confirmation_required and not valid_confirmation(...):
        return create_confirmation_required_output(...)

    return execute_tool(...)
```

### 16.3. Execution preview

Перед confirmation нужно формировать preview. На первом этапе preview может быть generic, на втором provider-specific:

- Terraform: `plan` summary.
- AWS: affected ARN/resources, region/account.
- Database: table/collection and operation type.
- Filesystem/object storage: bucket/key prefix.

## 17. ServerManager изменения

Файл: `src/smart_mcp_control_plane/services/server_manager.py`

### 17.1. Discovery metadata

`_tool_from_discovery` должен добавлять:

- stable tool id;
- source server id/key;
- provider;
- inferred and overridden risk metadata;
- original MCP name;
- namespaced Smart MCP name.

### 17.2. Safe MCP execution wrapper

Перед вызовом external MCP server:

- validate input schema;
- enforce timeout;
- sanitize logs;
- redact secrets in arguments and result;
- handle connection closed/timeouts;
- record server id and original tool name in audit.

### 17.3. Sandboxing external MCP servers

Для stdio servers:

- allowlist commands;
- env var allowlist;
- no arbitrary shell expansion;
- per-server timeout;
- process lifecycle cleanup;
- optional container sandbox later.

## 18. Frontend/UI изменения

Даже если основной интерфейс MCP-oriented, пользователю нужен понятный confirmation UX.

### 18.1. Добавить страницу или панель confirmations

Новый frontend feature:

```text
frontend/src/features/confirmations/
```

Функции:

- список pending confirmations;
- details drawer;
- risk badge;
- arguments preview;
- affected resources;
- confirm/reject actions;
- audit references.

### 18.2. Изменить Approvals UX

Approval должен перестать быть только informational:

- показать grant scope;
- approve/reject;
- expiry;
- linked confirmation;
- linked capsule/tool call.

### 18.3. Dynamic tools UX

Для Tool Capsule отображать:

- allowed tools;
- tools requiring confirmation;
- tools requiring approval;
- hidden/blocked tools with reasons.

## 19. Конфигурация

Файл: `src/smart_mcp_control_plane/config.py`

Добавить настройки:

```python
dynamic_tool_access_enabled: bool = True
dynamic_tool_discovery_enabled: bool = True
dynamic_tool_discovery_max_servers: int = 5
dynamic_tool_discovery_timeout_seconds: int = 10
dynamic_tool_discovery_cache_ttl_seconds: int = 300
dangerous_tools_visible_with_gates: bool = True
tool_confirmation_ttl_minutes: int = 10
tool_confirmation_require_phrase_for_l4_l5: bool = True
agent_confirmation_enabled: bool = False
agent_confirmation_max_default_risk: str = "L2"
approval_required_for_l5: bool = True
```

## 20. Тестовый план

### 20.1. Unit tests

Добавить tests для:

- `ToolRiskClassifier`;
- `PolicyEngine` decisions;
- stable arguments hash;
- `ToolConfirmationService`;
- approval grant matching;
- namespaced tool resolver;
- dynamic discovery candidate selection.

### 20.2. Integration tests

Расширить:

- `tests/test_api.py`
- `tests/test_mcp_http.py`
- `tests/test_llm_tool_context.py`

Сценарии:

1. `getMoreContext` запускает dynamic discovery и создает capsule с discovered provider tools.
2. Read-only tool выполняется без confirmation.
3. L3 mutate tool возвращает `confirmation_required` при первом вызове.
4. Confirmation с неправильным arguments hash отклоняется.
5. Confirmation с истекшим TTL отклоняется.
6. Confirmation одноразовая и не может быть использована повторно.
7. L5 tool требует approval и confirmation.
8. Rejected confirmation блокирует execution.
9. Agent без delegation не может подтвердить L4/L5.
10. MCP HTTP flow возвращает dynamic tools после context refresh.

### 20.3. Security regression tests

Проверить:

- dangerous tool не исполняется без confirmation;
- hidden/blocked tool нельзя вызвать через `capsule.call_tool`;
- direct call by old endpoint `/mcp/tools/call/{capsule_id}` тоже enforce-ит confirmation;
- stale capsule не дает выполнить confirmed action;
- confirmation от другой session/capsule/tool не подходит;
- arguments tampering invalidates confirmation.

## 21. Миграционный план внедрения

### Phase 0. Design hardening

Результат:

- согласованы decision states;
- согласованы risk levels;
- выбран UX для confirmation;
- зафиксированы правила agent confirmation.

### Phase 1. Data model and policy foundation

Изменения:

- добавить `confirmation_required`;
- добавить `ToolConfirmationRequest`;
- добавить store collection;
- добавить audit events;
- изменить `PolicyEngine`, чтобы dangerous tools больше не всегда становились `hidden`.

Критерий готовности:

- tests показывают `confirmation_required` для mutating tools.

### Phase 2. Confirmation service and call-time enforcement

Изменения:

- добавить `ToolConfirmationService`;
- изменить `ControlPlaneService.call_tool`;
- добавить REST endpoints для confirmations;
- добавить session-control tool `smartmcp.confirm_tool_call`.

Критерий готовности:

- dangerous tool невозможно выполнить без valid confirmation;
- valid confirmation одноразово разрешает execution.

### Phase 3. Dynamic MCP discovery in getMoreContext

Изменения:

- добавить `DynamicToolDiscoveryService`;
- встроить discovery перед LLM classification;
- добавить discovery audit events;
- добавить discovery cache;
- добавить risk classifier.

Критерий готовности:

- новые MCP tools становятся доступными в capsule без ручного `/api/mcp-servers/connect`.

### Phase 4. Approval grants

Изменения:

- расширить `ApprovalRequest`;
- добавить approve/reject endpoints;
- добавить grant matching;
- enforce approval before L4/L5 execution.

Критерий готовности:

- L5 tool требует approval + confirmation;
- approval scoped и expiring.

### Phase 5. MCP protocol polish

Изменения:

- поддержать `tools/list_changed` notifications;
- улучшить fallback `capsule.list_tools`;
- добавить tool annotations или description-based warnings;
- нормализовать REST и MCP HTTP session behavior.

Критерий готовности:

- клиенты с dynamic registry видят обновленный список;
- клиенты без dynamic registry работают через capsule bridge.

### Phase 6. Frontend confirmation UX

Изменения:

- добавить confirmations page/panel;
- обновить approvals page;
- показать gated tools в capsule UI;
- добавить clear risk copy.

Критерий готовности:

- пользователь может увидеть pending dangerous action и подтвердить или отклонить его.

## 22. Acceptance criteria

Фича считается реализованной, когда:

- Smart MCP может обнаруживать MCP tools on demand на основе prompt/session context.
- Tool Capsule refresh включает dynamically discovered tools.
- LLM может выбирать tools, но не может обходить deterministic policy.
- Dangerous tools видимы только с явным gated metadata или доступны только через gated wrapper.
- Первый вызов dangerous tool не исполняет действие, а возвращает `confirmation_required`.
- Confirmation привязан к exact session/capsule/tool/arguments hash.
- Confirmation имеет TTL и one-time use.
- L4/L5 действия требуют approval согласно workspace policy.
- Approval является scoped grant, а не просто governance записью.
- Все confirmation/approval/execution события записываются в audit.
- Старые endpoints не позволяют обойти confirmation gate.
- Tests покрывают read-only, plan-only, mutating, approval, stale/expired/tampered cases.

## 23. Риски и меры снижения

### 23.1. Риск: false negative в risk classification

Опасный tool может выглядеть безопасным из-за нейтрального названия.

Mitigation:

- catalog overrides;
- provider-specific rules;
- deny-by-default для неизвестных mutating schemas;
- manual review для low-confidence classification.

### 23.2. Риск: LLM выбирает опасный tool слишком охотно

Mitigation:

- LLM output advisory only;
- deterministic policy final;
- prompt требует предпочитать read/plan alternatives;
- dangerous tool requires confirmation.

### 23.3. Риск: confirmation replay

Mitigation:

- one-time token;
- token hash storage;
- arguments hash binding;
- capsule/session/tool binding;
- TTL;
- used status.

### 23.4. Риск: agent сам себя подтверждает

Mitigation:

- agent confirmation disabled by default;
- explicit delegation policy;
- max risk per agent;
- human required for L4/L5 by default.

### 23.5. Риск: external MCP server выполняет больше, чем заявлено

Mitigation:

- server allowlist;
- sandboxing;
- strict env handling;
- schema validation;
- provider trust level;
- audit raw server/tool metadata.

### 23.6. Риск: tool name collision

Mitigation:

- execute by `tool_id`;
- namespaced display names;
- compatibility resolver only as fallback;
- reject ambiguous names.

## 24. Рекомендуемый первый pull request

Первый PR должен быть минимальным foundation PR:

- добавить `confirmation_required` в `PolicyDecisionType`;
- добавить `ToolConfirmationRequest` и status enum;
- добавить `tool_confirmations` в store;
- добавить `ToolConfirmationService`;
- изменить `PolicyEngine`: `mutate` -> `confirmation_required`, `L4/L5` -> `approval_required` или `confirmation_required` по настройке;
- изменить `ControlPlaneService.call_tool`, чтобы dangerous tool возвращал `confirmation_required` вместо execution;
- добавить tests на policy и confirmation-required response;
- не включать пока live execution dangerous tools после confirmation, если нужно сократить риск.

Такой PR безопасно подготовит модель, не открывая direct apply path.

## 25. Рекомендуемый второй pull request

Второй PR должен включить actual confirmation execution:

- REST endpoints confirm/reject;
- MCP session tool `smartmcp.confirm_tool_call`;
- one-time confirmation token;
- call-time validation;
- execution after valid confirmation;
- audit events;
- tests на replay, tampering, expiry.

## 26. Рекомендуемый третий pull request

Третий PR должен включить dynamic discovery:

- `DynamicToolDiscoveryService`;
- discovery в `getMoreContext`;
- discovery cache;
- MCP server candidate selection;
- initial `ToolRiskClassifier`;
- tests с fake MCP server.

## 27. Итоговое решение

Smart MCP должен перейти от модели `static allowlist + hidden dangerous tools` к модели `dynamic session access manifest + deterministic policy + explicit confirmation/approval gates`.

Ключевой принцип: динамичность влияет только на обнаружение и выбор tools, но не на безопасность. Все dangerous calls должны проходить deterministic call-time enforcement, а подтверждение должно быть явным, scoped, expiring, одноразовым и полностью аудируемым.
