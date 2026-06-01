# План разработки LLM/OpenRouter Tool Capsule flow

**Задача:** реализовать функционал из `docs/LLM_OpenRouter_ToolCapsule_Integration_Plan_ru.md`.

**Режим:** planning only. Этот документ описывает последовательность реализации без внесения изменений в код.

**Текущий контекст кода:**

- Backend: FastAPI, Pydantic v2, Python package в `src/smart_mcp_control_plane`.
- Текущий Tool Capsule создается детерминированно в `ControlPlaneService.plan()` через `IntentClassifier` + `SmartToolRouter` + `PolicyEngine`.
- Внешняя LLM сейчас не вызывается.
- Store для core control-plane state сейчас in-memory (`InMemoryStore`).
- Conversation persistence уже имеет отдельный in-memory/Mongo abstraction, но core entities пока не вынесены в Mongo.
- Существующие MCP-like endpoints capsule-based: `GET /mcp/tools/list/{capsule_id}`, `POST /mcp/tools/call/{capsule_id}`.

---

## 1. Целевое поведение

Нужно добавить session-aware MCP flow:

1. MCP-клиент вызывает `getAllInstruments`.
2. SmartMCP не возвращает полный registry и не возвращает старую capsule напрямую.
3. SmartMCP возвращает единственный synthetic tool `getMoreContext` и подсказку: «Передай в функцию getMoreContext расширенное описание задачи пользователя».
4. MCP-клиент вызывает `getMoreContext(task_description, context_request_id)`.
5. SmartMCP вызывает OpenRouter LLM.
6. SmartMCP сохраняет в профиль сессии LLM request, raw response, parsed response и token usage.
7. SmartMCP формирует новую Tool Capsule, но только после deterministic filtering через policy/router.
8. Последующий list call в рамках завершенного context request может вернуть конкретные инструменты из актуальной капсулы.
9. Каждый новый list request должен снова инициировать уточнение контекста и пересборку capsule.

Ключевое правило: **LLM предлагает, SmartMCP решает**.

---

## 2. Основные проектные решения

### 2.1. Не менять старые capsule-based endpoints на первом шаге

Существующие endpoints оставить рабочими:

- `GET /mcp/tools/list/{capsule_id}`
- `POST /mcp/tools/call/{capsule_id}`

Новый flow добавить параллельно через session-aware endpoints:

- `GET /mcp/sessions/{session_id}/tools/list`
- `POST /mcp/sessions/{session_id}/tools/call`

Причина: не ломать текущий frontend vertical slice и существующие tests.

### 2.2. Для MVP хранить session profile и LLM interaction в `InMemoryStore`

Добавить in-memory коллекции. Mongo persistence оставить следующим этапом.

Причина: текущий core control-plane state уже in-memory, а задача — интеграция LLM flow без пересборки persistence слоя.

### 2.3. OpenRouter client должен иметь mock-friendly интерфейс

Ввести протокол `LLMClient`, чтобы тесты не ходили в реальный OpenRouter.

### 2.4. LLM response валидировать через Pydantic schema

Нельзя парсить произвольный текст. Любой ответ LLM должен проходить typed validation. Невалидный JSON -> deterministic error `llm_invalid_response`.

### 2.5. Tool Capsule создавать через выделенный public method, а не напрямую копировать private `_create_capsule`

Сейчас `_create_capsule()` private внутри `ControlPlaneService`. Для нового orchestrator лучше добавить безопасный public method, например:

- `create_capsule_from_intent(...)`

Он должен централизованно:

- создавать fingerprint;
- сохранять capsule;
- писать audit;
- поддерживать `replacement_of`, `update_reason`, `version`.

---

## 3. Новые и изменяемые модели

Файл: `src/smart_mcp_control_plane/domain/models.py`

### 3.1. Новые enum/status модели

Добавить:

- `SessionToolContextStatus`
  - `empty`
  - `awaiting_context`
  - `llm_processing`
  - `capsule_ready`
  - `failed`

- `LLMInteractionStatus`
  - `ok`
  - `failed`

- `ToolContextRequestStatus`
  - `awaiting_context`
  - `consumed`
  - `stale`
  - `failed`

- при необходимости `ToolCapsuleSource`
  - `rule_based`
  - `llm_assisted`

### 3.2. `SessionProfile`

Добавить модель:

- `organization_id`
- `workspace_id`
- `user_id`
- `agent_id`
- `session_id`
- `status`
- `current_context_request_id`
- `current_capsule_id`
- `last_user_task_context`
- `llm_provider`
- `llm_model`
- `llm_interaction_ids`
- `created_at`
- `updated_at` (если поддерживать; иначе можно ограничиться `created_at` для MVP)

### 3.3. `ToolContextRequest`

Добавить модель:

- `session_id`
- `organization_id`
- `workspace_id`
- `user_id`
- `agent_id`
- `status`
- `clarification_prompt`
- `task_description`
- `capsule_id`
- `llm_interaction_id`
- `created_at`
- `completed_at`

### 3.4. `LLMInteraction`

Добавить модель:

- `session_id`
- `context_request_id`
- `provider`
- `model`
- `request_prompt`
- `response_text`
- `parsed_response`
- `input_tokens`
- `output_tokens`
- `total_tokens`
- `latency_ms`
- `status`
- `error_message`

### 3.5. `LLMToolContextResult`

Можно разместить в новом `services/llm_client.py` или в domain models. Предпочтительно в `services/llm_client.py`, потому что это contract внешнего adapter слоя, а не core domain entity.

Поля:

- `intent`
- `workload_type`
- `cloud_provider`
- `risk_mode`
- `budget_limit_monthly`
- `selected_tool_names`
- `excluded_tool_names`
- `clarification_needed`
- `clarification_questions`
- `confidence`
- `reasoning_summary`

---

## 4. Store changes

Файл: `src/smart_mcp_control_plane/services/store.py`

Добавить in-memory коллекции:

- `session_profiles: dict[str, SessionProfile]`
- `tool_context_requests: dict[str, ToolContextRequest]`
- `llm_interactions: dict[str, LLMInteraction]`

Ключ для `session_profiles` лучше `session_id`, так как endpoint session-aware.

---

## 5. Config changes

Файл: `src/smart_mcp_control_plane/config.py`

Добавить settings:

- `llm_provider: str = "openrouter"`
- `openrouter_api_key: str = ""`
- `openrouter_base_url: str = "https://openrouter.ai/api/v1"`
- `llm_model: str = "qwen/qwen3-coder"` или другой default, согласованный с продуктом
- `llm_timeout_seconds: int = 30`
- `llm_max_tokens: int = 1200`
- `llm_temperature: float = 0.1`
- `llm_request_logging_enabled: bool = True`

В env это будет `SMART_MCP_LLM_MODEL`, `SMART_MCP_OPENROUTER_API_KEY` и т.д.

Важно: отсутствие API key не должно ломать весь app startup, если тесты используют fake client или если LLM flow не вызывается. Ошибка должна возникать при попытке реального LLM call: `llm_unavailable`.

---

## 6. LLM client layer

### 6.1. Новый файл `services/llm_client.py`

Содержит:

- `LLMClient` protocol
- `LLMUsage` model
- `LLMToolContextResult` model
- `LLMToolContextResponse` model
- `LLMClientError` или использование `ServiceError`

Метод:

```python
async def classify_tool_context(
    *,
    session_id: str,
    context_request_id: str,
    task_description: str,
    available_tools: list[Tool],
) -> LLMToolContextResponse:
    ...
```

### 6.2. Новый файл `services/openrouter_llm_client.py`

Реализует `OpenRouterLLMClient`.

Технические детали:

- использовать `httpx.AsyncClient`;
- добавить `httpx` в production dependencies, не только в dev;
- endpoint: `${openrouter_base_url}/chat/completions`;
- headers:
  - `Authorization: Bearer ...`
  - `Content-Type: application/json`
  - опционально `HTTP-Referer`, `X-Title` позже;
- payload:
  - `model`
  - `messages`
  - `temperature`
  - `max_tokens`
  - `response_format` если поддерживается моделью/OpenRouter режимом;
- извлекать `choices[0].message.content`;
- извлекать `usage.prompt_tokens`, `usage.completion_tokens`, `usage.total_tokens`.

### 6.3. Prompt construction

В client или отдельном helper определить:

- system prompt: роль SmartMCP Tool Capsule Planner, запрет direct apply, JSON only;
- user prompt: `task_description`, список доступных tools с name/description/category/provider/risk/mutability/tags.

Не отправлять секреты, credentials, raw cloud metadata.

### 6.4. JSON parsing

Алгоритм:

1. Взять raw content.
2. Попытаться `json.loads(raw_content)`.
3. Если модель вернула fenced block, аккуратно извлечь JSON object.
4. Провалидировать через `LLMToolContextResult`.
5. При ошибке -> `llm_invalid_response`.

---

## 7. Tool context orchestrator

Новый файл: `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`

### 7.1. Ответственность

- управляет session profile;
- создает `ToolContextRequest`;
- возвращает synthetic `getMoreContext` tool;
- принимает `task_description`;
- вызывает LLM;
- сохраняет LLM interaction;
- конвертирует LLM result в `IntentClassificationResult`;
- вызывает deterministic policy/router;
- создает/обновляет Tool Capsule;
- возвращает concrete tools для готовой capsule.

### 7.2. Метод `start_context_request(session_id)`

Вызывается из session-aware `tools/list`, если нужно начать новый request.

Действия:

1. Найти или создать `SessionProfile`.
2. Если есть предыдущий `current_context_request_id`, пометить его `stale`, если он не consumed.
3. Создать новый `ToolContextRequest` со статусом `awaiting_context`.
4. Обновить profile:
   - `status = awaiting_context`
   - `current_context_request_id = new_id`
   - `current_capsule_id = None` или оставить history, но не считать active
5. Записать audit event `llm_context_requested`.
6. Вернуть response со synthetic tool `getMoreContext`.

### 7.3. Метод `complete_context_request(session_id, context_request_id, task_description)`

Вызывается при tool call `getMoreContext`.

Действия:

1. Проверить profile существует.
2. Проверить `context_request_id` актуален.
3. Проверить request status `awaiting_context`.
4. Проверить billing balance > 0, иначе `insufficient_balance`.
5. Перевести profile в `llm_processing`.
6. Вызвать `llm_client.classify_tool_context(...)`.
7. В любом случае сохранить `LLMInteraction`, включая failed calls.
8. Если LLM failed -> profile `failed`, request `failed`, error.
9. Если LLM ok:
   - конвертировать в `IntentClassificationResult`;
   - выбрать candidate tools по LLM names, но не доверять им напрямую;
   - выполнить policy filtering;
   - создать capsule;
   - request `consumed`;
   - profile `capsule_ready`, `current_capsule_id = capsule.id`.
10. Вернуть `ToolOutput` или dedicated response с capsule summary + token usage.

### 7.4. Метод `list_current_tools(session_id, context_request_id=None)`

Нужен, если поддержать list после `getMoreContext`, не инициируя новый reset.

Решение для MVP:

- `GET /mcp/sessions/{session_id}/tools/list` без query всегда стартует новый context request и возвращает `getMoreContext`.
- `GET /mcp/sessions/{session_id}/tools/list?context_request_id=...` после successful `getMoreContext` возвращает tools из capsule, если request status `consumed` и привязан `capsule_id`.

Это устраняет конфликт между требованием «каждый новый getAllInstruments уточняет заново» и необходимостью получить tools после `getMoreContext`.

---

## 8. Capsule creation refactor

Файл: `src/smart_mcp_control_plane/services/control_plane.py`

### 8.1. Добавить public method

Добавить метод, который переиспользует текущую private логику:

```python
def create_capsule_from_intent(
    *,
    session_id: str,
    prompt: str,
    intent: IntentClassificationResult,
    selected_tools: list[Tool],
    hidden_tools: list[HiddenTool],
    replacement_of: str | None = None,
    update_reason: str = "llm_context_refresh",
) -> ToolCapsule:
    ...
```

### 8.2. Не ломать `plan()`

`plan()` может продолжить использовать rule-based `IntentClassifier` и existing flow.

Внутренне можно перевести `plan()` на новый `create_capsule_from_intent()` для уменьшения дублирования, но с сохранением текущих response/tests.

### 8.3. Artifact generation

В новом session-aware `getMoreContext` flow capsule может создаваться без artifact. Это нормально, потому что задача — вернуть инструменты. Artifact создается позже при вызове соответствующих tools или старым `plan()` flow.

Если нужно сохранять совместимость tool implementations, учесть, что некоторые tools сейчас ищут artifact по capsule id и могут вернуть `artifact_missing`.

Минимальное решение:

- не генерировать artifact в `getMoreContext`;
- tools типа `iac.generate_terraform`, `cost.estimate_monthly`, `security.review_plan` при call могут требовать отдельного planning artifact;
- либо в следующем этапе добавить lazy artifact generation при первом вызове planning/iac tool.

Рекомендуемый MVP для этого функционала: после `getMoreContext` создавать capsule, но artifact bundle не создавать автоматически, чтобы не смешивать routing и planning.

---

## 9. API schemas

Файл: `src/smart_mcp_control_plane/api/schemas.py`

Добавить:

### 9.1. `SessionToolsListResponse`

Поля:

- `tools: list[dict[str, Any]]`
- `state: str`
- `session_id: str`
- `context_request_id: str | None`
- `capsule_id: str | None`
- `clarification_prompt: str | None`

### 9.2. `SessionToolCallRequest`

Можно переиспользовать `ToolCallRequest`, но лучше добавить отдельный schema или расширить аргументы через обычный `ToolCallRequest`.

Для `getMoreContext` required arguments:

- `context_request_id`
- `task_description`

### 9.3. `SessionToolCallResponse`

Можно вернуть `ToolCallResponse`, но полезнее добавить:

- `result: ToolOutput`
- `state: str`
- `context_request_id: str | None`
- `capsule_id: str | None`
- `llm_usage: dict | None`

---

## 10. API router changes

Файл: `src/smart_mcp_control_plane/api/router.py`

Добавить зависимости:

- `tool_context_orchestrator = app_state.tool_context_orchestrator`

Новые endpoints:

### 10.1. `GET /mcp/sessions/{session_id}/tools/list`

Behavior:

- если query `context_request_id` отсутствует: вызвать `start_context_request()`;
- если query `context_request_id` присутствует: вызвать `list_tools_for_completed_context()`;
- маппить `ServiceError` в HTTP как сейчас.

### 10.2. `POST /mcp/sessions/{session_id}/tools/call`

Behavior:

- если `tool_name == "getMoreContext"`: вызвать `complete_context_request()`;
- иначе:
  - найти active capsule в session profile;
  - проксировать в `ControlPlaneService.call_tool(capsule_id, tool_name, arguments)`;
  - если capsule отсутствует -> `tool_context_required`.

---

## 11. Bootstrap changes

Файл: `src/smart_mcp_control_plane/services/bootstrap.py`

### 11.1. AppState

Добавить:

- `tool_context_orchestrator: ToolContextOrchestrator`
- `llm_client: LLMClient`

### 11.2. Build order

1. Создать store.
2. Seed org/workspace/user/agent/tools.
3. Создать `ControlPlaneService`.
4. Создать `LLMClient`:
   - если provider `openrouter`: `OpenRouterLLMClient(settings)`.
5. Создать `ToolContextOrchestrator(store, service, llm_client, policy/router или service.router)`.
6. Вернуть в `AppState`.

### 11.3. Testing hook

Чтобы тесты могли заменить LLM на fake, есть 2 варианта:

- параметр `build_app_state(llm_client: LLMClient | None = None)`;
- или после `create_app()` в тесте заменить `app.state.app_state.llm_client/orchestrator.llm_client`.

Рекомендуется первый вариант, но он потребует изменить `create_app()` signature для тестов. Более простой MVP: fake client class в bootstrap при `SMART_MCP_LLM_PROVIDER=fake`.

Лучшее инженерное решение: `create_app(app_state: AppState | None = None)` или `build_app_state(llm_client=None)`.

---

## 12. Audit events

Файл: `domain/models.py` enum `AuditEventType`.

Добавить:

- `llm_context_requested`
- `llm_request_sent`
- `llm_response_received`
- `llm_response_parse_failed`
- `llm_usage_recorded`
- `session_capsule_refreshed`

Где писать:

- `start_context_request()` -> `llm_context_requested`
- перед call -> `llm_request_sent`
- success -> `llm_response_received`, `llm_usage_recorded`, `session_capsule_refreshed`
- parse error -> `llm_response_parse_failed`

Важно: audit event data не должен содержать секреты. Для MVP можно хранить prompt/response в `LLMInteraction`, но в audit лучше писать summary/id.

---

## 13. Security / privacy safeguards

1. Не отправлять в LLM secrets/credentials.
2. Не отправлять raw cloud metadata без redaction.
3. Не позволять LLM выбирать hidden/dangerous tools напрямую.
4. Всегда валидировать JSON response.
5. Всегда применять `PolicyEngine` после LLM.
6. При failure LLM возвращать deterministic error.
7. Логировать token usage и модель.
8. Не хранить chain-of-thought; только `reasoning_summary`.

---

## 14. Dependency changes

Файл: `pyproject.toml`

Сейчас `httpx` находится только в dev optional dependencies, но OpenRouter client должен использовать HTTP в runtime.

Нужно перенести/добавить:

- `httpx>=0.27.0,<1.0.0`

в `[project].dependencies`.

Проверить текущую строку dev dependency: там указан `pytest>=9.0.3,<9.0.0`, что выглядит как невозможный диапазон. Не исправлять в рамках этой задачи без отдельного решения, но отметить как потенциальный blocker тестового запуска.

---

## 15. Тесты

### 15.1. Новый файл `tests/test_llm_tool_context.py`

Покрыть:

1. `GET /mcp/sessions/session-1/tools/list` возвращает только `getMoreContext`.
2. Response содержит `state=awaiting_context`, `context_request_id`, `clarification_prompt`.
3. `POST /mcp/sessions/session-1/tools/call` с `getMoreContext` и fake LLM создает capsule.
4. LLM interaction записан в `store.llm_interactions`.
5. Token usage сохранен.
6. Dangerous tool, предложенный fake LLM, не попадает в selected tools и оказывается hidden.
7. `GET tools/list?context_request_id=...` после successful `getMoreContext` возвращает selected concrete tools.
8. Новый `GET tools/list` без context_request_id переводит session обратно в `awaiting_context` и не возвращает old tools.
9. Устаревший `context_request_id` при `getMoreContext` возвращает `stale_context_request`.
10. Invalid JSON/fake invalid response возвращает `llm_invalid_response`.
11. Missing API key при real OpenRouter client возвращает `llm_unavailable`, но app startup не падает.

### 15.2. Regression tests для старого flow

Существующие tests в `tests/test_api.py` и `tests/test_conversation_streaming.py` должны остаться зелеными.

Особенно проверить:

- `test_end_to_end_plan_flow_and_tool_listing`
- `test_hidden_tool_returns_deterministic_error`
- `test_tool_calls_return_structured_outputs`
- streaming tests

### 15.3. Mock strategy

Добавить fake LLM client:

- либо в tests;
- либо production `FakeLLMClient` не добавлять, чтобы не плодить runtime code;
- предпочтительно через test app factory injection.

---

## 16. Implementation sequence

### Phase 1. Domain/config/store foundation

Изменения:

- добавить enum/status/domain models;
- добавить store collections;
- добавить config settings;
- добавить audit event enum values.

Проверка:

- existing tests still import domain models;
- app starts without OpenRouter key.

### Phase 2. LLM client abstraction

Изменения:

- добавить `LLMClient` protocol;
- добавить OpenRouter implementation;
- добавить JSON schema parsing;
- добавить token usage extraction;
- перенести `httpx` в runtime dependencies.

Проверка:

- unit tests на parsing valid/invalid response;
- no real network calls in tests.

### Phase 3. ControlPlane capsule creation refactor

Изменения:

- добавить public method для capsule creation from intent;
- `plan()` использовать существующее поведение;
- не ломать artifact generation;
- не менять semantics старого `/api/control-plane/plan`.

Проверка:

- old API tests pass.

### Phase 4. ToolContextOrchestrator

Изменения:

- реализовать session profile state machine;
- реализовать `start_context_request`;
- реализовать `complete_context_request`;
- реализовать LLM interaction logging;
- реализовать selected/hidden tool finalization.

Проверка:

- unit tests на orchestrator с fake LLM.

### Phase 5. Session-aware MCP API

Изменения:

- добавить schemas;
- добавить endpoints в router;
- проксировать non-`getMoreContext` tool calls через active capsule.

Проверка:

- integration tests full flow.

### Phase 6. Error/fallback hardening

Изменения:

- добавить reason codes;
- убедиться, что stale context, invalid LLM response, unavailable LLM дают predictable HTTP errors;
- audit/logging для failures.

Проверка:

- negative tests.

### Phase 7. Optional UI/debug follow-up

Не обязательно для backend MVP, но полезно:

- добавить frontend API methods для session-aware flow;
- отобразить context request, model, token usage, capsule refresh в Assistant Run / Policies / Audit.

Этот этап выполнять только после backend tests.

---

## 17. Acceptance criteria

Функционал считается готовым, когда:

1. `GET /mcp/sessions/{session_id}/tools/list` без context request возвращает только `getMoreContext`.
2. `getMoreContext` принимает расширенное описание задачи и вызывает LLM через mockable LLM client.
3. OpenRouter model задается через env.
4. LLM request, raw response, parsed response и token usage сохраняются в session profile/LLMInteraction.
5. Tool Capsule создается только после deterministic policy filtering.
6. Dangerous tools не попадают в callable selected tools даже если LLM их предложила.
7. Повторный новый `getAllInstruments` заново требует уточнения контекста.
8. Старый capsule-based MCP flow и `/api/control-plane/plan` не сломаны.
9. Все новые и старые backend tests проходят.

---

## 18. Open questions before implementation

Эти вопросы не блокируют MVP, но стоит зафиксировать до разработки UI/продового MCP compatibility:

1. Какой canonical model id использовать по умолчанию для OpenRouter: Qwen, DeepSeek, GLM или другой?
2. Нужно ли `getMoreContext` сразу возвращать concrete tools или только capsule summary, а concrete tools отдавать через следующий list call?
3. Нужно ли генерировать artifact bundle сразу после `getMoreContext`, или capsule-only достаточно для MCP tool discovery?
4. Нужно ли уже сейчас добавлять Mongo persistence для `SessionProfile`/`LLMInteraction`, или оставить in-memory до следующей итерации?

Рекомендации MVP:

- model id брать из env, default сделать безопасным placeholder/documented default;
- `getMoreContext` возвращает capsule summary + token usage, а concrete tools доступны через `GET tools/list?context_request_id=...`;
- artifact не генерировать на этапе tool discovery;
- persistence оставить in-memory.

# Реализация

# Session-aware LLM/OpenRouter Tool Capsule flow

**Дата обновления:** 01 июня 2026  
**Статус:** implemented in backend MVP  
**Audience:** backend/frontend engineers, QA, product/design handoff

---

## 1. Что реализовано

В backend добавлен новый session-aware MCP flow, который работает параллельно со старым capsule-based flow и не ломает существующий vertical slice.

### Старый flow сохранен

- `POST /api/control-plane/plan`
- `GET /mcp/tools/list/{capsule_id}`
- `POST /mcp/tools/call/{capsule_id}`

Этот путь по-прежнему создает `ToolCapsule` и `ArtifactBundle` сразу.

### Новый flow добавлен

- `GET /mcp/sessions/{session_id}/tools/list`
- `POST /mcp/sessions/{session_id}/tools/call`

Этот путь сначала собирает уточненный контекст через synthetic tool `getMoreContext`, затем формирует Tool Capsule с помощью LLM, deterministic policy и router.

Ключевое правило: **LLM предлагает, SmartMCP решает**.

---

## 2. Как теперь работает session-aware MCP flow

### Шаг 1. Клиент запрашивает список инструментов

`GET /mcp/sessions/{session_id}/tools/list`

Если `context_request_id` не передан, backend:

1. создает или обновляет `SessionProfile`;
2. помечает старый незавершенный `ToolContextRequest` как `stale`;
3. создает новый `ToolContextRequest` в статусе `awaiting_context`;
4. возвращает только synthetic tool `getMoreContext`.

Пример ответа:

```json
{
  "tools": [
    {
      "name": "getMoreContext",
      "description": "Передай в функцию getMoreContext расширенное описание задачи пользователя.",
      "inputSchema": {
        "type": "object",
        "required": ["context_request_id", "task_description"],
        "properties": {
          "context_request_id": {"type": "string"},
          "task_description": {"type": "string"}
        }
      },
      "outputSchema": {"type": "object"},
      "provider": "smartmcp",
      "category": "session_control"
    }
  ],
  "state": "awaiting_context",
  "session_id": "session-1",
  "context_request_id": "...",
  "capsule_id": null,
  "clarification_prompt": "Передай в функцию getMoreContext расширенное описание задачи пользователя."
}
```

### Шаг 2. Клиент передает расширенное описание задачи

`POST /mcp/sessions/{session_id}/tools/call`

```json
{
  "tool_name": "getMoreContext",
  "arguments": {
    "context_request_id": "...",
    "task_description": "Plan a FastAPI SaaS application on AWS under 300 USD/month."
  }
}
```

Backend:

1. проверяет актуальность `context_request_id`;
2. проверяет billing (`insufficient_balance` при `balance <= 0`);
3. вызывает `LLMClient.classify_tool_context(...)`;
4. сохраняет `LLMInteraction`;
5. конвертирует LLM output в `IntentClassificationResult`;
6. фильтрует candidate tools через `PolicyEngine` и `SmartToolRouter`;
7. создает новую `ToolCapsule` через `ControlPlaneService.create_capsule_from_intent(...)`;
8. обновляет `SessionProfile.current_capsule_id`.

Пример ответа:

```json
{
  "result": {
    "status": "ok",
    "summary": "Created session Tool Capsule from enriched context.",
    "data": {
      "capsuleId": "...",
      "selectedToolNames": ["planning.generate_architecture", "iac.generate_terraform"],
      "hiddenToolNames": ["aws.apply_terraform"],
      "confidence": 0.91,
      "reasoningSummary": "Selected planning tools and one dangerous suggestion for policy filtering."
    },
    "evidence": ["LLM suggestions were filtered by deterministic SmartMCP policy."],
    "warnings": [],
    "policy_decision": "allowed",
    "audit_event_id": "..."
  },
  "state": "capsule_ready",
  "context_request_id": "...",
  "capsule_id": "...",
  "llm_usage": {
    "input_tokens": 11,
    "output_tokens": 22,
    "total_tokens": 33
  }
}
```

### Шаг 3. Клиент получает concrete tools

`GET /mcp/sessions/{session_id}/tools/list?context_request_id=...`

Если request уже `consumed`, backend возвращает конкретные tools из capsule.

### Шаг 4. Клиент вызывает concrete tool

`POST /mcp/sessions/{session_id}/tools/call`

Если `tool_name != getMoreContext`, запрос автоматически проксируется в `ControlPlaneService.call_tool(...)` через `SessionProfile.current_capsule_id`.

---

## 3. Реализованные модели и state

### Новые статусы

- `SessionToolContextStatus`: `empty`, `awaiting_context`, `llm_processing`, `capsule_ready`, `failed`
- `ToolContextRequestStatus`: `awaiting_context`, `consumed`, `stale`, `failed`
- `LLMInteractionStatus`: `ok`, `failed`
- `ToolCapsuleSource`: `rule_based`, `llm_assisted`

### Новые сущности

- `SessionProfile`
- `ToolContextRequest`
- `LLMInteraction`

### Новые store collections

- `session_profiles`
- `tool_context_requests`
- `llm_interactions`

Хранение пока in-memory.

---

## 4. Реализованный LLM слой

### Файлы

- `src/smart_mcp_control_plane/services/llm_client.py`
- `src/smart_mcp_control_plane/services/openrouter_llm_client.py`
- `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`

### Реальные settings

- `SMART_MCP_LLM_PROVIDER`
- `SMART_MCP_OPENROUTER_API_KEY`
- `SMART_MCP_OPENROUTER_BASE_URL`
- `SMART_MCP_LLM_MODEL`
- `SMART_MCP_LLM_TIMEOUT_SECONDS`
- `SMART_MCP_LLM_MAX_TOKENS`
- `SMART_MCP_LLM_TEMPERATURE`
- `SMART_MCP_LLM_REQUEST_LOGGING_ENABLED`

### Реальный runtime behavior

- production HTTP клиент использует `httpx.AsyncClient`;
- отсутствие OpenRouter API key **не** ломает startup;
- ошибка появляется только при реальном LLM call как `llm_unavailable`;
- для тестов используется injected fake client через `build_app_state(llm_client=...)`.

### JSON contract от LLM

Backend ожидает JSON, который валидируется через `LLMToolContextResult`.

Важно: в текущей реализации `excluded_tool_names` — это список строк, не список объектов.

```json
{
  "intent": "architecture_planning",
  "workload_type": "saas_web_app",
  "cloud_provider": "aws",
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

---

## 5. Политики и ограничения

### Что LLM не может сделать

LLM не может напрямую раскрыть dangerous tools.

Например:

- `aws.apply_terraform`
- `aws.delete_resource`

Даже если LLM предложила такой tool в `selected_tool_names`, итоговый список все равно проходит через deterministic policy и dangerous tools попадают в `hidden_tools`.

### Artifact generation в новом flow

Session-aware flow **не** создает `ArtifactBundle` автоматически.

Это означает:

- `planning.generate_architecture` работает с fallback summary, если artifact отсутствует;
- `iac.generate_terraform`, `cost.estimate_monthly`, `security.review_plan` могут вернуть `artifact_missing`, если capsule была создана через новый session-aware flow без старого `/api/control-plane/plan`.

Это текущее MVP-ограничение, а не ошибка интеграции.

---

## 6. Новые deterministic errors

Реализованы и покрыты тестами:

- `tool_context_required`
- `stale_context_request`
- `invalid_context_request_state`
- `invalid_tool_arguments`
- `llm_unavailable`
- `llm_invalid_response`
- `insufficient_balance`

Старые deterministic errors capsule-based flow также сохранены.

---

## 7. Audit events

Для нового LLM flow добавлены audit events:

- `llm_context_requested`
- `llm_request_sent`
- `llm_response_received`
- `llm_response_parse_failed`
- `llm_usage_recorded`
- `session_capsule_refreshed`

В audit хранится summary и identifiers. Raw prompt/response сохраняются в `LLMInteraction`.

---

## 8. Тестовое покрытие

Новый flow покрыт в `tests/test_llm_tool_context.py`.

Проверяется:

- возврат только `getMoreContext` на новый `tools/list`;
- capsule creation после `getMoreContext`;
- сохранение `LLMInteraction` и token usage;
- hidden filtering для dangerous tools;
- `tools/list?context_request_id=...` после completion;
- reset session обратно в `awaiting_context` при новом list-запросе;
- proxy concrete tool calls через active capsule;
- stale request handling;
- invalid LLM response handling;
- missing OpenRouter key behavior;
- audit events для session-aware LLM flow.

---

## 9. Что еще не реализовано

- Mongo persistence для `SessionProfile`, `ToolContextRequest`, `LLMInteraction`;
- lazy artifact generation для session-aware capsule-only flow;
- UI surface для отображения `context_request_id`, token usage и LLM interaction history;
- lifespan migration вместо FastAPI `on_event`.

---

## 10. Source of truth in code

- `src/smart_mcp_control_plane/api/router.py`
- `src/smart_mcp_control_plane/api/schemas.py`
- `src/smart_mcp_control_plane/domain/models.py`
- `src/smart_mcp_control_plane/services/control_plane.py`
- `src/smart_mcp_control_plane/services/llm_client.py`
- `src/smart_mcp_control_plane/services/openrouter_llm_client.py`
- `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`
- `tests/test_llm_tool_context.py`
