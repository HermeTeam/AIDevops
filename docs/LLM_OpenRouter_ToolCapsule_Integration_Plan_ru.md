# План интеграции LLM/модельного слоя (OpenRouter) для динамического формирования Tool Capsule

**Дата:** 01 июня 2026  
**Статус:** backend MVP implemented; документ обновлен как design + implementation reference  
**Контекст:** Smart MCP Cloud Control Plane (FastAPI), текущий vertical slice без внешней LLM, deterministic policy + routing + Tool Capsule.

---

## 1. Цель

Интегрировать LLM/модельный слой через OpenRouter так, чтобы:

- каждый запрос MCP-клиента `getAllInstruments` (эквивалент `tools/list`) сначала возвращал уточняющий запрос-подсказку;
- клиент вызывал `getMoreContext` с расширенным описанием задачи пользователя;
- SmartMCP вызывал выбранную LLM и на основе ответа (с последующим deterministic policy filtering) формировал/обновлял `Tool Capsule`;
- после этого MCP-клиент получал конкретный список инструментов из сформированной капсулы;
- при каждом новом `getAllInstruments` происходила повторная просьба уточнить контекст и пересборка инструментов капсулы.

Дополнительно:

- модель по умолчанию задается через env при запуске;
- архитектура не должна блокировать будущую возможность, чтобы пользователь сам выбирал LLM;
- при каждом LLM вызове писать в профиль сессии: request, response, token usage.

---

## 2. Ключевой принцип безопасности

LLM — **advisor layer**, но **не** источник истины.

Финальное решение всегда принимает deterministic слой:

- `PolicyEngine` (deny/hide semantics)
- `SmartToolRouter` (top-K, max visible, обязательные категории)
- billing / RBAC (в будущем)

LLM не должна мочь «разрешить» опасные инструменты (`apply/delete`) и не должна обходить policy decisions.

---

## 3. Целевой пользовательский flow (MCP)

```text
MCP client -> getAllInstruments
   -> SmartMCP: возвращает "getMoreContext" + prompt-уточнение
MCP client -> getMoreContext(task_description)
   -> SmartMCP: вызывает LLM, сохраняет request/response/tokens
   -> SmartMCP: policy-aware routing -> создает/обновляет Tool Capsule
MCP client -> getAllInstruments (после getMoreContext)
   -> SmartMCP: возвращает конкретные tools из актуальной капсулы
```

Требование «при каждом новом getAllInstruments повторно уточнять» реализуется через обязательный reset состояния в `awaiting_context` при новом list-запросе.

---

## 4. Состояние и жизненный цикл

### 4.1. Session profile state machine

Состояния:

- `empty`
- `awaiting_context`
- `llm_processing`
- `capsule_ready`
- `failed`

Переходы:

- `getAllInstruments` всегда переводит сессию в `awaiting_context` и возвращает только `getMoreContext`.
- `getMoreContext` переводит в `llm_processing` -> `capsule_ready` (или `failed`).

### 4.2. Идентификаторы обновления

Чтобы различать «новый запрос на инструменты» и «получение инструментов после уточнения», вводится:

- `context_request_id` (генерируется при каждом `getAllInstruments`)

`getMoreContext` должен ссылаться на актуальный `context_request_id`. Если клиент прислал устаревший — возвращать deterministic error `stale_context_request`.

---

## 5. API/контракты (MCP)

Текущее API capsule-based:

- `GET /mcp/tools/list/{capsule_id}`
- `POST /mcp/tools/call/{capsule_id}`

Добавить session-aware API (рекомендовано для новой логики):

- `GET /mcp/sessions/{session_id}/tools/list`
- `POST /mcp/sessions/{session_id}/tools/call`

### 5.1. Ответ `tools/list` в состоянии awaiting_context

Возвращаем только 1 tool:

- `getMoreContext`

и поле-подсказку:

- `clarificationPrompt`: «Передай в функцию getMoreContext расширенное описание задачи пользователя»

### 5.2. Вызов `getMoreContext`

Payload:

```json
{
  "tool_name": "getMoreContext",
  "arguments": {
    "context_request_id": "...",
    "task_description": "..."
  }
}
```

Результат:

- создается `Tool Capsule` (новая версия)
- возвращается capsule summary + token usage

---

## 6. LLM слой (OpenRouter)

### 6.1. Настройки (env)

Добавить в `SMART_MCP_` settings:

- `LLM_PROVIDER=openrouter`
- `OPENROUTER_API_KEY`
- `OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`
- `LLM_MODEL=...`
- `LLM_TIMEOUT_SECONDS`
- `LLM_MAX_TOKENS`
- `LLM_TEMPERATURE`

### 6.2. Интерфейс LLM клиента

Определить протокол:

- `class LLMClient(Protocol)`

и реализацию:

- `OpenRouterLLMClient`

LLM client должен:

- формировать запрос (system+user prompt)
- отправлять в OpenRouter
- вытаскивать `usage` (input/output/total tokens) из ответа
- возвращать typed результат

### 6.3. Формат ответа LLM (строго JSON)

LLM должна возвращать JSON по schema:

```json
{
  "intent": "architecture_planning|security_review|cost_estimate|cloud_inventory|...",
  "workload_type": "saas_web_app|ai_backend|media_upload_app|...",
  "cloud_provider": "one of runtime-available provider ids from allmcps/",
  "provider_confidence": 0.91,
  "provider_reasoning_summary": "Why this provider best matches the request.",
  "risk_mode": "plan_only|read_only|review_first",
  "budget_limit_monthly": 300,
  "selected_tool_names": ["iac.generate_terraform", "cost.estimate_monthly"],
  "excluded_tool_names": ["aws.apply_terraform"],
  "clarification_needed": false,
  "clarification_questions": [],
  "confidence": 0.84,
  "reasoning_summary": "..."
}
```

Важно: хранить только `reasoning_summary`, не chain-of-thought.

---

## 7. Orchestration: как из LLM результата сделать Tool Capsule

Pipeline:

1. Получить `available_providers` из runtime catalog (`allmcps/`) и `available_tools` из Tool Registry.
2. Отправить в LLM `task_description + available_providers + available_tools`.
3. Провалидировать JSON ответ schema.
4. Проверить, что `cloud_provider` принадлежит runtime-списку доступных providers.
5. Сматчить `selected_tool_names` с реальными tool’ами registry.
5. Прогнать каждый tool через `PolicyEngine`.
6. Применить `SmartToolRouter` (max visible, mandatory categories).
7. Создать `ToolCapsule` с:
   - selected tools
   - hidden tools + deterministic reason codes
   - TTL
   - context fingerprint
   - version
8. Записать audit events (LLM call, capsule rebuild, причины скрытия).

---

## 8. Профиль сессии и логирование LLM вызовов

Добавить сущности:

- `SessionProfile`
- `LLMInteraction`
- `ToolContextRequest`

Запись при каждом LLM вызове:

- `session_id`
- `provider`
- `model`
- `request_prompt` (system+user или их сводка)
- `response_text` (raw)
- `parsed_response` (json)
- `input_tokens`
- `output_tokens`
- `total_tokens`
- `latency_ms`
- `status`
- `error_message` (если было)

Хранение MVP:

- in-memory store

Дальше:

- Mongo persistence

---

## 9. Изменения по коду (точки встраивания)

### 9.1. Новые файлы

- `src/smart_mcp_control_plane/services/llm_client.py`
- `src/smart_mcp_control_plane/services/openrouter_llm_client.py`
- `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`

### 9.2. Изменяемые файлы

- `src/smart_mcp_control_plane/config.py` — новые env settings
- `src/smart_mcp_control_plane/domain/models.py` — новые entity модели
- `src/smart_mcp_control_plane/services/store.py` — новые in-memory коллекции
- `src/smart_mcp_control_plane/services/bootstrap.py` — сборка AppState с LLM client/orchestrator
- `src/smart_mcp_control_plane/api/router.py` — новые session-aware MCP endpoints

---

## 10. Ошибки и fallback

Deterministic reason codes:

- `tool_context_required`
- `stale_context_request`
- `llm_unavailable`
- `llm_invalid_response`
- `llm_timeout`

---

## 11. Реальный статус реализации на 01 июня 2026

Ниже перечислено то, что уже реализовано в backend коде.

### 11.1. Реализованные файлы

- `src/smart_mcp_control_plane/services/llm_client.py`
- `src/smart_mcp_control_plane/services/openrouter_llm_client.py`
- `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`

### 11.2. Реализованные модели и store

Добавлены:

- `SessionProfile`
- `ToolContextRequest`
- `LLMInteraction`
- `SessionToolContextStatus`
- `ToolContextRequestStatus`
- `LLMInteractionStatus`
- `ToolCapsuleSource`

В `InMemoryStore` добавлены:

- `session_profiles`
- `tool_context_requests`
- `llm_interactions`

### 11.3. Реализованные API endpoints

- `GET /mcp/sessions/{session_id}/tools/list`
- `POST /mcp/sessions/{session_id}/tools/call`

Behavior:

- `GET /mcp/sessions/{session_id}/tools/list` без query всегда создает новый `context_request_id` и возвращает только `getMoreContext`;
- `GET /mcp/sessions/{session_id}/tools/list?context_request_id=...` возвращает concrete tools только для `consumed` request;
- `POST /mcp/sessions/{session_id}/tools/call` вызывает orchestrator, если `tool_name == getMoreContext`, и иначе проксирует вызов в active capsule.

### 11.4. Реализованные audit events

- `llm_context_requested`
- `llm_request_sent`
- `llm_response_received`
- `llm_response_parse_failed`
- `llm_usage_recorded`
- `session_capsule_refreshed`

### 11.5. Реализованные ограничения MVP

- session-aware flow не генерирует `ArtifactBundle` автоматически;
- некоторые tools (`iac.generate_terraform`, `cost.estimate_monthly`, `security.review_plan`) могут вернуть `artifact_missing`, если capsule была создана только через session-aware flow;
- persistence для новых session/LLM entities пока in-memory.

### 11.6. Реализованные тесты

Новый flow покрыт в `tests/test_llm_tool_context.py`.

Проверяется:

- discovery через `getMoreContext`;
- capsule creation;
- token usage persistence;
- dangerous tool filtering;
- stale context request handling;
- invalid LLM response handling;
- missing OpenRouter key handling;
- audit trail нового flow.
- `policy_denied`
- `insufficient_balance`

Fallback behavior:

- если LLM недоступна или ответ невалиден: вернуть `tool_context_required` с уточняющими вопросами или safe reduced-scope (например, `read_only` набор) по продуктовой политике.

---

## 11. Тест-план

### 11.1. Unit tests

- `tools/list` без контекста -> только `getMoreContext`
- `getMoreContext` вызывает mocked LLM client
- LLM response -> capsule created
- dangerous tools предложенные LLM -> hidden by policy
- token usage записан в `SessionProfile/LLMInteraction`
- новый `tools/list` -> reset в `awaiting_context`

### 11.2. Integration tests

- full flow: list -> moreContext -> list
- negative flow: stale context_request_id
- negative flow: LLM invalid JSON

---

## 12. Неблокирующая эволюция: выбор модели пользователем

На MVP модель определяется env.

Архитектурно заложить:

- `ModelSelection(source=env_default|user_preference|workspace_policy, provider, model)`

Позже:

- user profile preference
- workspace allowed model list
- billing-aware model selection
- fallback model

---

## 13. Этапы внедрения (итерации)

1. Добавить domain + store + config для LLM.
2. Реализовать OpenRouter client (HTTP + token usage).
3. Реализовать orchestrator + session profile state machine.
4. Добавить session-aware MCP endpoints.
5. Добавить audit событий по LLM.
6. Добавить тесты.
7. При необходимости обновить frontend/UI для демонстрации flow.
