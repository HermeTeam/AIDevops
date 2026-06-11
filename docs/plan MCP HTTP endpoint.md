# План: MCP HTTP endpoint для SmartMCP (Phase 1)

## Цель

Добавить в SmartMCP стандартный MCP HTTP endpoint `POST /mcp` + `DELETE /mcp`,
чтобы любой MCP-совместимый клиент (Claude Code, Codex, OpenCode, KiloCode) мог
подключаться к SmartMCP по HTTP/HTTPS без stdio-адаптера.

## Фазирование

| Фаза | Что входит | Статус |
|------|-----------|--------|
| **Phase 1 — этот план** | `POST /mcp` (JSON-RPC), `DELETE /mcp` (session terminate), `completion/complete` (argument autocompletion), session lifecycle, per-session locking | **текущий** |
| Phase 2 | `GET /mcp` с SSE stream, server→client notifications, progress/cancel | отдельный план |
| Phase 3 | OAuth / bearer token auth, API key management | отдельный план |
| Phase 4 | Multi-tenant isolation, per-org session scoping | отдельный план |

## Контекст

- **Текущее состояние:** есть REST endpoints `/mcp/sessions/{id}/tools/list` и
  `/mcp/sessions/{id}/tools/call`, которые реализуют session-based
  `getMoreContext` протокол. Есть stdio-адаптер
  `tests/fixtures/smart_mcp_inspector_stdio_server.py`.
- **Целевое состояние:** добавить стандартный MCP JSON-RPC over HTTP endpoint,
  совместимый со спецификацией MCP Streamable HTTP (spec 2025-06-18), который
  работает поверх того же `ToolContextOrchestrator` и `ControlPlaneService`.

## Что НЕ входит в этот план

- SSE streaming (`GET /mcp` с `text/event-stream`). Phase 2.
- OAuth / token-based аутентификация. Phase 3.
- Multi-tenant / multi-organization изоляция. Phase 4.
- Server-initiated requests к клиенту. Phase 2.
- `notifications/progress` и `notifications/cancelled`. Phase 2.

---

## State Machine

Состояния MCP HTTP сессии и допустимые transitions:

```
                    initialize
  ┌──────────┐  ──────────────►  ┌──────────────┐
  │ (none)   │                   │ initialized  │
  └──────────┘                   └──────┬───────┘
                                        │
                          notifications/initialized
                                        │
                                        ▼
                                 ┌──────────────┐
                                 │   active     │◄────────┐
                                 └──────┬───────┘         │
                                        │                 │
                              tools/list (first)          │
                                        │                 │
                                        ▼                 │
                              ┌──────────────────┐       │
                              │ awaiting_context │       │
                              └──────┬───────────┘       │
                                     │                   │
                          tools/call(getMoreContext)     │
                                     │                   │
                                     ▼                   │
                              ┌──────────────┐           │
                              │ llm_processing│          │
                              └──────┬───────┘           │
                                     │                   │
                              LLM response OK            │
                                     │                   │
                                     ▼                   │
                              ┌──────────────┐           │
                              │ capsule_ready │──────────┘
                              └──────┬───────┘   (new tools/list
                                     │            starts fresh cycle)
                              tools/call(tool)
                                     │
                                     ▼
                              ┌──────────────┐
                              │ capsule_ready │  (stays in same state)
                              └──────────────┘

  В любой момент:
    DELETE /mcp  →  ┌──────────┐
                    │ (none)   │  (session destroyed)
                    └──────────┘

    capsule TTL expired  →  ┌──────────────┐
                            │   expired    │  → tools/list returns error,
                            └──────────────┘    client must re-initiate
```

### Таблица transitions

| From | Event | To | Side effects |
|------|-------|----|--------------|
| (none) | `initialize` | `initialized` | Создать session, вернуть `Mcp-Session-Id` |
| `initialized` | `notifications/initialized` | `active` | Отметить сессию как готовую |
| `active` | `tools/list` (first) | `awaiting_context` | Создать `ToolContextRequest` |
| `awaiting_context` | `tools/list` (repeat) | `awaiting_context` | Вернуть тот же `getMoreContext` |
| `awaiting_context` | `tools/call(getMoreContext)` | `llm_processing` | Вызвать LLM |
| `llm_processing` | LLM success | `capsule_ready` | Создать `ToolCapsule` |
| `llm_processing` | LLM failure | `failed` | Записать error |
| `capsule_ready` | `tools/list` | `capsule_ready` | Вернуть tools из capsule |
| `capsule_ready` | `tools/call(tool)` | `capsule_ready` | Выполнить tool |
| `capsule_ready` | capsule TTL expired | `expired` | Mark expired |
| `expired` | `tools/list` | `awaiting_context` | Auto-reset, новый context request |
| `failed` | `tools/list` | `awaiting_context` | Auto-reset, новый context request |
| any | `DELETE /mcp` | (none) | Удалить session state |

---

## Session Lifecycle

### Создание

Сессия создаётся при первом `initialize` без `Mcp-Session-Id` header.
Server генерирует `session_id = uuid4().hex` и возвращает его в response header
`Mcp-Session-Id`.

### TTL и cleanup

| Параметр | Значение | Описание |
|----------|----------|----------|
| `session_ttl_minutes` | `60` | Максимальное время жизни сессии |
| `idle_ttl_minutes` | `30` | Время без запросов до auto-cleanup |
| `capsule_ttl_minutes` | `30` (существующий) | TTL capsule внутри сессии |

**Cleanup strategy:** background task каждые 5 минут сканирует
`store.session_profiles` и удаляет:
- сессии с `updated_at` старше `idle_ttl_minutes`;
- сессии с `created_at` старше `session_ttl_minutes`.

### Orphan sessions

Если клиент отключился без `DELETE /mcp`, сессия остаётся в памяти до
cleanup. Для MVP это допустимо — `InMemoryStore` не персистентен.

### DELETE /mcp

Клиент отправляет `DELETE /mcp` с header `Mcp-Session-Id`.
Server:
1. Валидирует session exists
2. Удаляет `SessionProfile` из `store.session_profiles`
3. Удаляет связанные `ToolContextRequest` из `store.tool_context_requests`
4. Удаляет связанные `ToolCapsule` из `store.capsules`
5. Пишет audit event `session_terminated` с причиной `client_delete`
6. Возвращает `200 OK`

Если session не найден → `404 Not Found`.

**Audit payload минимум:**

```python
profile = self.store.session_profiles.get(session_id)
audit = self.service.record_audit(
    AuditEventType.session_capsule_refreshed,  # заменить на dedicated type при расширении enum
    summary="Client terminated MCP HTTP session.",
    data={
        "sessionId": session_id,
        "reason": "client_delete",
        "hadCapsule": bool(profile and profile.current_capsule_id),
        "hadContextRequest": bool(profile and profile.current_context_request_id),
    },
)
```

> Для Phase 1 допустимо использовать существующий generic audit event type с
> новым `reason`, если отдельный `AuditEventType.session_terminated` пока не
> добавляется. Предпочтительный вариант — добавить dedicated enum value.

---

## Concurrency Policy

### Per-session locking

Каждая сессия защищена `asyncio.Lock`, чтобы исключить race conditions
при параллельных запросах от одного клиента.

```python
class StreamableMcpHandler:
    def __init__(self, ...):
        self._session_locks: dict[str, asyncio.Lock] = {}

    def _get_session_lock(self, session_id: str) -> asyncio.Lock:
        if session_id not in self._session_locks:
            self._session_locks[session_id] = asyncio.Lock()
        return self._session_locks[session_id]
```

### Правила

| Сценарий | Поведение |
|----------|-----------|
| Два `tools/list` одновременно | Второй ждёт lock, возвращает тот же результат |
| `tools/call(getMoreContext)` + `tools/list` одновременно | `tools/list` ждёт завершения LLM, потом возвращает capsule tools |
| Два `tools/call(tool)` одновременно | Второй ждёт lock, выполняется последовательно |
| `DELETE /mcp` во время `tools/call` | DELETE ждёт lock, потом уничтожает session |

### Lock cleanup

При `DELETE /mcp` lock удаляется из `_session_locks`. Background cleanup
также удаляет locks для expired sessions.

### Cleanup locking semantics

Cleanup не должен разрушать session state, пока по ней выполняется активный
request.

Правило Phase 1:

- cleanup перед уничтожением сессии пытается получить её `asyncio.Lock`;
- если lock уже занят активным request'ом, cleanup **пропускает** эту сессию и
  повторно проверяет её на следующем цикле;
- `DELETE /mcp` ведёт себя иначе: он **ждёт lock**, чтобы гарантированно
  завершить сессию после окончания активного запроса.

Рекомендуемая реализация:

```python
async def cleanup_expired_sessions(self) -> int:
    now = utc_now()
    removed = 0
    for sid in self._expired_session_ids(now):
        lock = self._session_locks.get(sid)
        if lock is None:
            self._destroy_session(sid)
            removed += 1
            continue

        # Non-blocking cleanup policy: skip active sessions.
        if lock.locked():
            continue

        async with lock:
            # Re-check expiry after acquiring lock.
            if self._is_session_expired(sid, now):
                self._destroy_session(sid)
                removed += 1
    return removed
```

Это гарантирует:

- cleanup не рвёт in-flight `tools/call(getMoreContext)`;
- cleanup не удаляет session между `tools/list` и `tools/call` внутри одного
  активного request window;
- session destruction остаётся сериализованным per-session.

---

## Security Minimum (MVP)

| Требование | Реализация |
|------------|-----------|
| Bind to localhost | `uvicorn --host 127.0.0.1` по умолчанию |
| Origin validation | В production: reject requests без `Origin` или с неизвестным `Origin`. В dev: log warning |
| Rate limiting | Опционально: `SMART_MCP_MCP_RATE_LIMIT_RPM=60` (requests per minute per session) |
| Request size limit | Max 1 MB per POST body |
| No secrets in logs | Не логировать `task_description` и tool arguments в production |

Для HTTPS — reverse proxy (nginx) с TLS termination. Backend слушает только
`127.0.0.1:8000`.

---

## HTTP Compatibility Matrix

### Поддерживается в Phase 1

| HTTP Method | Endpoint | Поведение |
|-------------|----------|-----------|
| `POST` | `/mcp` | JSON-RPC request/response |
| `DELETE` | `/mcp` | Session termination |

### НЕ поддерживается в Phase 1

| HTTP Method | Endpoint | Статус |
|-------------|----------|--------|
| `GET` | `/mcp` | `405 Method Not Allowed` |
| SSE streaming | — | Phase 2 |
| Server→client requests | — | Phase 2 |
| `notifications/progress` | — | Phase 2 |
| `notifications/cancelled` | — | Phase 2 |

### JSON-RPC методы

| Method | Phase 1 | Описание |
|--------|---------|----------|
| `initialize` | ✅ | Capability negotiation, session creation |
| `notifications/initialized` | ✅ | Client ready signal |
| `ping` | ✅ | Health check |
| `tools/list` | ✅ | Tool discovery (stateful) |
| `tools/call` | ✅ | Tool execution |
| `resources/list` | ✅ | Returns empty `[]` |
| `prompts/list` | ✅ | Returns empty `[]` |
| `logging/setLevel` | ❌ | Phase 2 |
| `completion/complete` | ✅ | Argument autocompletion for tool params |

---

## Error Contract

### HTTP status codes

| Сценарий | HTTP Status | Content-Type | Body |
|----------|-------------|-------------|------|
| JSON-RPC request → ответ | `200 OK` | `application/json` | JSON-RPC result |
| Notification (без `id`) | `202 Accepted` | — | empty |
| Неизвестный session | `404 Not Found` | `application/json` | JSON-RPC error |
| Нет `Mcp-Session-Id` после init | `400 Bad Request` | `application/json` | JSON-RPC error |
| Неверный `Content-Type` | `400 Bad Request` | `application/json` | JSON-RPC error |
| Неверный `Accept` | `406 Not Acceptable` | `application/json` | JSON-RPC error |
| Неверный `Origin` (production) | `403 Forbidden` | `application/json` | JSON-RPC error |
| Request body > 1 MB | `413 Payload Too Large` | — | empty |
| `GET /mcp` | `405 Method Not Allowed` | — | empty |
| `DELETE /mcp` без session | `404 Not Found` | — | empty |
| `DELETE /mcp` с session | `200 OK` | — | empty |

### JSON-RPC error codes

| SmartMCP reason_code | JSON-RPC code | JSON-RPC message | HTTP status |
|----------------------|---------------|-----------------|-------------|
| `tool_not_in_capsule` | `-32602` | Tool not available in current capsule | `200` |
| `hidden_tool` | `-32602` | Tool is hidden by policy | `200` |
| `capsule_expired` | `-32000` | Capsule has expired, call tools/list to refresh | `200` |
| `insufficient_balance` | `-32001` | Workspace balance depleted | `200` |
| `tool_context_required` | `-32002` | Call getMoreContext first | `200` |
| `stale_context_request` | `-32003` | Context request is stale, call tools/list | `200` |
| `not_found` | `-32602` | Resource not found | `200` |
| `bad_request` | `-32602` | Invalid params | `200` |
| `forbidden` | `-32000` | Forbidden | `200` |
| (unknown) | `-32603` | Internal error | `200` |

> Примечание: JSON-RPC ошибки tool-level возвращаются внутри `200 OK` response
> с `error` полем в JSON-RPC envelope. HTTP-level ошибки (`400`, `404`, `405`)
> используются только для transport-level проблем.

---

## Client Compatibility Matrix

| Клиент | Transport type | Config key | Ожидаемое поведение | Smoke test |
|--------|---------------|------------|-------------------|------------|
| **Claude Code** | `http` (streamable-http) | `.mcp.json` → `type: "http"` | Full handshake: `initialize` → `initialized` → `tools/list` → `tools/call` | `claude mcp add --transport http smartmcp http://localhost:8000/mcp` → `/mcp` |
| **Codex** | Streamable HTTP | `~/.codex/config.toml` → `url = "..."` | Full handshake | `codex` → verify tools visible |
| **OpenCode** | `local` (stdio) или `sse`/`http` | `opencode.json` → `mcp.smartmcp` | **Требует проверки:** OpenCode может использовать `sse` type для HTTP. Если `sse` type ожидает `GET /mcp` с SSE stream — не будет работать в Phase 1. Альтернатива: `type: "local"` с stdio adapter. | Проверить оба варианта |
| **KiloCode** | `remote` | `kilo.json` → `mcp.smartmcp.type: "remote"` | Full handshake | `/mcps` → verify connected |

### Известные риски совместимости

1. **OpenCode `type: "sse"`** — если OpenCode требует `GET /mcp` с SSE stream
   для transport type `"sse"`, Phase 1 не будет работать. В этом случае
   использовать `type: "local"` с stdio adapter как fallback.
2. **Claude Code `alwaysLoad`** — если сервер не отвечает за 5 секунд при
   startup, Claude Code может пометить его как failed. Убедиться, что
   `initialize` отвечает быстро (< 1s).
3. **Codex `bearer_token_env_var`** — в Phase 1 auth не реализован, поэтому
   этот параметр не нужен.

---

## Пошаговый план реализации

### Шаг 1. Обновление `getMoreContextTool` на английский

**Файл:** `src/smart_mcp_control_plane/services/tool_context_orchestrator.py`

Заменить русскоязычные description и clarification_prompt на английские, т.к.
MCP endpoint — публичный и должен быть на английском.

```python
GET_MORE_CONTEXT_TOOL = {
    "name": "getMoreContext",
    "description": "Describe your cloud infrastructure task in detail. The system will use this description to select the most relevant tools for your session.",
    "inputSchema": {
        "type": "object",
        "required": ["context_request_id", "task_description"],
        "properties": {
            "context_request_id": {
                "type": "string",
                "description": "The context request ID from tools/list response."
            },
            "task_description": {
                "type": "string",
                "description": "Detailed description of your cloud infrastructure task."
            },
        },
    },
    "outputSchema": {"type": "object"},
    "provider": "smartmcp",
    "category": "session_control",
}
```

И в `start_context_request`:

```python
clarification_prompt=(
    "Describe your cloud infrastructure task in detail. "
    "Call getMoreContext with the context_request_id and your task description."
),
```

---

### Шаг 2. Новый модуль `api/mcp_http_handler.py`

**Файл:** `src/smart_mcp_control_plane/api/mcp_http_handler.py`

Создать handler, который принимает JSON-RPC запросы через `POST /mcp` и
обрабатывает `DELETE /mcp`. Это **асинхронный** handler, потому что
`complete_context_request` вызывает LLM через `await`.

#### 2.1 Структура handler

```python
class McpHttpHandler:
    """
    Processes JSON-RPC requests over HTTP according to MCP Streamable HTTP spec.
    Phase 1: POST-only (no SSE/GET). Supports DELETE for session termination.
    """

    PROTOCOL_VERSION = "2025-06-18"
    SERVER_NAME = "smart-mcp-control-plane"
    SERVER_VERSION = "0.2.0"

    def __init__(
        self,
        orchestrator: ToolContextOrchestrator,
        store: InMemoryStore,
        service: ControlPlaneService,
        *,
        strict_init: bool = True,
    ):
        self.orchestrator = orchestrator
        self.store = store
        self.service = service
        self.strict_init = strict_init  # reject tools/list before initialized
        self._initialized_sessions: set[str] = set()
        self._session_locks: dict[str, asyncio.Lock] = {}
        self._session_created_at: dict[str, datetime] = {}
        self._session_last_active: dict[str, datetime] = {}
```

#### 2.2 Точка входа — `handle_post`

```python
async def handle_post(
    self, body: dict, headers: dict
) -> tuple[int, dict | None, dict[str, str]]:
    """
    Returns (status_code, json_body_or_none, response_headers).
    json_body_or_none → 202 Accepted (no body).
    """
```

Алгоритм:

1. Validate `Content-Type: application/json`
2. Validate `Accept` contains `application/json`
3. Validate JSON-RPC envelope (`jsonrpc: "2.0"`, `method` present)
4. Extract `Mcp-Session-Id` from headers
5. Если method == `initialize`:
   - Session ID опционален (создаётся новый если не передан)
   - Вернуть capabilities + `Mcp-Session-Id` в response header
6. Если method == `notifications/initialized`:
   - Session ID обязателен
   - Отметить сессию как инициализированную
   - Вернуть `202 Accepted` (no body)
7. Для всех остальных методов:
   - Session ID обязателен
   - Если `strict_init=True` и сессия не инициализирована → error
   - Acquire per-session lock
   - Dispatch by method name
   - Update `last_active` timestamp

#### 2.3 Точка входа — `handle_delete`

```python
async def handle_delete(self, headers: dict) -> tuple[int, dict[str, str]]:
    """
    Handle DELETE /mcp — terminate session.
    Returns (status_code, response_headers).
    """
```

Алгоритм:

1. Extract `Mcp-Session-Id` from headers
2. Если нет session ID → `400 Bad Request`
3. Если session не найден → `404 Not Found`
4. Acquire per-session lock
5. Удалить session state:
   - `store.session_profiles`
   - `store.tool_context_requests` (все requests для этой session)
   - `store.capsules` (capsule, связанный с session)
   - `self._initialized_sessions`
   - `self._session_locks`
   - `self._session_created_at`
   - `self._session_last_active`
6. Вернуть `200 OK`

#### 2.4 Методы JSON-RPC

| JSON-RPC method | Behaviour |
|---|---|
| `initialize` | Создать session, вернуть capabilities + `Mcp-Session-Id` header |
| `notifications/initialized` | Отметить сессию как ready, ответить `202` |
| `ping` | Вернуть `{}` |
| `tools/list` | Stateful: вернуть `getMoreContext` или capsule tools (см. state machine) |
| `tools/call` | Делегировать в orchestrator |
| `completion/complete` | Автодополнение аргументов tools на основе inputSchema |
| `resources/list` | Вернуть `{"resources": []}` |
| `prompts/list` | Вернуть `{"prompts": []}` |

#### 2.5 Логика `tools/list` (stateful)

```python
async def _handle_tools_list(self, session_id: str) -> dict:
    profile = self.store.session_profiles.get(session_id)

    # No session or empty → start context request
    if profile is None or profile.status == SessionToolContextStatus.empty:
        profile, request, tools = self.orchestrator.start_context_request(session_id)
        return {"tools": [self._tool_dict_to_mcp(t) for t in tools]}

    # Awaiting context → return getMoreContext (idempotent)
    if profile.status == SessionToolContextStatus.awaiting_context:
        return {"tools": [GET_MORE_CONTEXT_TOOL]}

    # Capsule ready → return real tools
    if profile.status == SessionToolContextStatus.capsule_ready:
        # Check capsule expiry
        capsule = self.store.capsules.get(profile.current_capsule_id)
        if capsule and capsule.is_expired():
            # Auto-reset: start fresh context request
            profile, request, tools = self.orchestrator.start_context_request(session_id)
            return {"tools": [self._tool_dict_to_mcp(t) for t in tools]}
        capsule_tools = self.service.list_tools(profile.current_capsule_id)
        return {"tools": [self._tool_to_mcp(t) for t in capsule_tools]}

    # Failed or expired → auto-reset
    if profile.status in (SessionToolContextStatus.failed, SessionToolContextStatus.expired):
        profile, request, tools = self.orchestrator.start_context_request(session_id)
        return {"tools": [self._tool_dict_to_mcp(t) for t in tools]}

    # llm_processing → still waiting, return getMoreContext
    return {"tools": [GET_MORE_CONTEXT_TOOL]}
```

#### 2.6 Логика `tools/call`

```python
async def _handle_tools_call(self, session_id: str, params: dict) -> dict:
    name = params.get("name")
    arguments = params.get("arguments", {})

    if name == "getMoreContext":
        context_request_id = arguments.get("context_request_id")
        task_description = arguments.get("task_description")
        if not isinstance(context_request_id, str) or not isinstance(task_description, str):
            raise ServiceError(
                "invalid_tool_arguments",
                "getMoreContext requires context_request_id and task_description string arguments.",
                400,
            )
        result, profile, request, usage = await self.orchestrator.complete_context_request(
            session_id=session_id,
            context_request_id=context_request_id,
            task_description=task_description,
        )
        return {
            "content": [{"type": "text", "text": json.dumps(result.data, ensure_ascii=False)}],
            "structuredContent": result.data,
            "isError": False,
        }
    else:
        result = self.orchestrator.call_session_tool(
            session_id=session_id,
            tool_name=name,
            arguments=arguments,
        )
        return {
            "content": [{"type": "text", "text": json.dumps(result.data, ensure_ascii=False)}],
            "structuredContent": result.data,
            "isError": result.status == "error",
        }
```

#### 2.7 Логика `completion/complete`

MCP `completion/complete` позволяет клиенту запросить автодополнение значений
аргументов tool. Клиент отправляет `ref` (ссылка на tool) и `argument`
(имя аргумента + текущее частичное значение), сервер возвращает список
подходящих значений.

**Request:**
```json
{
  "ref": {"type": "ref/tool", "name": "tool_name"},
  "argument": {"name": "arg_name", "value": "partial"}
}
```

**Response:**
```json
{
  "completion": {
    "values": ["value1", "value2"],
    "hasMore": false,
    "total": 2
  }
}
```

**Логика для SmartMCP:**

**Scope Phase 1:**

- поддерживаются только **schema-derived completions**:
  - `enum` в `inputSchema`;
  - `oneOf` / `anyOf` с `enum`;
  - boolean → `true` / `false`;
  - специальные SmartMCP cases, описанные ниже.
- не поддерживаются **dynamic/provider-backed completions**:
  - live cloud inventory lookups;
  - remote MCP server calls ради подсказок;
  - completions на основе AWS/DigitalOcean API;
  - completions, зависящие от внешних catalog/discovery запросов.

**Visibility policy:**

- `getMoreContext` completion доступен всегда после `initialize`, потому что он
  является частью session bootstrap flow.
- completion для остальных tools доступен **только если tool видим в текущем
  session scope**:
  - в `capsule_ready` — только для tools из `current_capsule_id`;
  - в `awaiting_context` / `llm_processing` / `failed` / `expired` — только
    `getMoreContext`, остальные tools не получают completions;
  - completion не должен раскрывать hidden tools или tools вне current capsule.

```python
async def _handle_completion(self, session_id: str, params: dict) -> dict:
    ref = params.get("ref", {})
    argument = params.get("argument", {})
    tool_name = ref.get("name", "")
    arg_name = argument.get("name", "")
    arg_value = argument.get("value", "")

    # 1. getMoreContext: autocomplete context_request_id
    if tool_name == "getMoreContext" and arg_name == "context_request_id":
        profile = self.store.session_profiles.get(session_id)
        if profile and profile.current_context_request_id:
            rid = profile.current_context_request_id
            if rid.startswith(arg_value):
                return {"completion": {"values": [rid], "hasMore": False, "total": 1}}
        return {"completion": {"values": [], "hasMore": False, "total": 0}}

    # 2. Visibility policy: only tools visible in current session scope
    profile = self.store.session_profiles.get(session_id)
    if not profile or profile.status != SessionToolContextStatus.capsule_ready:
        return {"completion": {"values": [], "hasMore": False, "total": 0}}

    visible_tools = self.service.list_tools(profile.current_capsule_id)
    tool = next((t for t in visible_tools if t.name == tool_name), None)

    if tool is None:
        return {"completion": {"values": [], "hasMore": False, "total": 0}}

    # 3. Extract enum values from inputSchema for the given argument
    input_schema = tool.input_schema or {}
    properties = input_schema.get("properties", {})
    arg_schema = properties.get(arg_name, {})

    candidates = []

    # 3a. Direct enum in argument schema
    if "enum" in arg_schema:
        candidates = [str(v) for v in arg_schema["enum"]]

    # 3b. oneOf/anyOf with enum values
    for key in ("oneOf", "anyOf"):
        for variant in arg_schema.get(key, []):
            if "enum" in variant:
                candidates.extend(str(v) for v in variant["enum"])

    # 3c. Boolean type → true/false
    if arg_schema.get("type") == "boolean" and not candidates:
        candidates = ["true", "false"]

    # 4. Filter by prefix match
    if arg_value:
        candidates = [c for c in candidates if c.lower().startswith(arg_value.lower())]

    # 5. Cap at 100 results
    has_more = len(candidates) > 100
    candidates = candidates[:100]

    return {
        "completion": {
            "values": candidates,
            "hasMore": has_more,
            "total": len(candidates),
        }
    }
```

**Capabilities в `initialize` response:**

```python
def _handle_initialize(self, body: dict) -> tuple[dict, dict[str, str]]:
    session_id = self._create_session()
    result = {
        "protocolVersion": self.PROTOCOL_VERSION,
        "capabilities": {
            "tools": {"listChanged": False},
            "completions": {},
        },
        "serverInfo": {
            "name": self.SERVER_NAME,
            "version": self.SERVER_VERSION,
        },
    }
    headers = {"Mcp-Session-Id": session_id}
    return result, headers
```

---

#### 2.8 Сериализация Tool → MCP schema

```python
def _tool_to_mcp(self, tool: Tool) -> dict:
    input_schema = tool.input_schema or {"type": "object", "properties": {}}
    if input_schema.get("type") != "object":
        input_schema = {"type": "object", "properties": {}}
    return {
        "name": tool.name,
        "description": tool.description,
        "inputSchema": input_schema,
        "annotations": {
            "title": tool.name,
            "readOnlyHint": tool.mutability == "read",
            "destructiveHint": tool.mutability == "mutate",
            "idempotentHint": True,
        },
    }

def _tool_dict_to_mcp(self, tool_dict: dict) -> dict:
    """Convert raw tool dict (like GET_MORE_CONTEXT_TOOL) to MCP schema."""
    input_schema = tool_dict.get("inputSchema", {"type": "object", "properties": {}})
    return {
        "name": tool_dict["name"],
        "description": tool_dict["description"],
        "inputSchema": input_schema,
    }
```

#### 2.8 Session management

```python
def _create_session(self) -> str:
    session_id = uuid.uuid4().hex
    now = utc_now()
    self._session_created_at[session_id] = now
    self._session_last_active[session_id] = now
    return session_id

def _require_session(self, headers: dict) -> str | None:
    """Extract Mcp-Session-Id. Returns None if not present."""
    return headers.get("mcp-session-id") or headers.get("Mcp-Session-Id")

def _validate_session_active(self, session_id: str) -> None:
    """Check session exists and is initialized."""
    if session_id not in self._initialized_sessions:
        raise SessionError("session_not_initialized", "Session has not completed initialization.")
    if session_id not in self._session_created_at:
        raise SessionError("session_not_found", "Session not found.")

def _get_session_lock(self, session_id: str) -> asyncio.Lock:
    if session_id not in self._session_locks:
        self._session_locks[session_id] = asyncio.Lock()
    return self._session_locks[session_id]
```

#### 2.9 Background cleanup

```python
async def cleanup_expired_sessions(self) -> int:
    """Remove expired sessions. Call periodically (e.g., every 5 minutes)."""
    now = utc_now()
    to_remove = []
    for sid, created in self._session_created_at.items():
        age = (now - created).total_seconds() / 60
        idle = (now - self._session_last_active.get(sid, created)).total_seconds() / 60
        if age > self.session_ttl_minutes or idle > self.idle_ttl_minutes:
            to_remove.append(sid)
    for sid in to_remove:
        self._destroy_session(sid)
    return len(to_remove)

def _destroy_session(self, session_id: str) -> None:
    """Remove all state for a session."""
    self._initialized_sessions.discard(session_id)
    self._session_locks.pop(session_id, None)
    self._session_created_at.pop(session_id, None)
    self._session_last_active.pop(session_id, None)
    # Clean up store entities
    profile = self.store.session_profiles.pop(session_id, None)
    if profile:
        if profile.current_capsule_id:
            self.store.capsules.pop(profile.current_capsule_id, None)
        if profile.current_context_request_id:
            self.store.tool_context_requests.pop(profile.current_context_request_id, None)
```

#### 2.10 JSON-RPC envelope helpers

```python
@staticmethod
def _jsonrpc_result(request_id: Any, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}

@staticmethod
def _jsonrpc_error(request_id: Any, code: int, message: str, data: dict | None = None) -> dict:
    error = {"code": code, "message": message}
    if data:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}
```

#### 2.11 Error mapping

```python
_SERVICE_ERROR_MAP = {
    "tool_not_in_capsule":    (-32602, "Tool not available in current capsule"),
    "hidden_tool":            (-32602, "Tool is hidden by policy"),
    "capsule_expired":        (-32000, "Capsule has expired, call tools/list to refresh"),
    "insufficient_balance":   (-32001, "Workspace balance depleted"),
    "tool_context_required":  (-32002, "Call getMoreContext first"),
    "stale_context_request":  (-32003, "Context request is stale, call tools/list to restart"),
    "not_found":              (-32602, "Resource not found"),
    "bad_request":            (-32602, "Invalid params"),
    "forbidden":              (-32000, "Forbidden"),
}
```

---

### Шаг 3. Новый FastAPI router `POST /mcp` + `DELETE /mcp`

**Файл:** `src/smart_mcp_control_plane/api/mcp_http_router.py`

```python
import json
from fastapi import APIRouter, Request, Response
from smart_mcp_control_plane.api.mcp_http_handler import McpHttpHandler
from smart_mcp_control_plane.services.bootstrap import AppState

def create_mcp_http_router(app_state: AppState) -> APIRouter:
    handler = McpHttpHandler(
        orchestrator=app_state.tool_context_orchestrator,
        store=app_state.service.store,
        service=app_state.service,
    )
    router = APIRouter()

    @router.post("/mcp")
    async def mcp_post(request: Request) -> Response:
        body = await request.json()
        status, json_body, response_headers = await handler.handle_post(
            body=body,
            headers=dict(request.headers),
        )
        return Response(
            content=json.dumps(json_body) if json_body else None,
            status_code=status,
            headers=response_headers,
            media_type="application/json" if json_body else None,
        )

    @router.delete("/mcp")
    async def mcp_delete(request: Request) -> Response:
        status, response_headers = await handler.handle_delete(
            headers=dict(request.headers),
        )
        return Response(status_code=status, headers=response_headers)

    @router.get("/mcp")
    async def mcp_get() -> Response:
        """GET /mcp is not supported in Phase 1 (no SSE)."""
        return Response(status_code=405, headers={"Allow": "POST, DELETE"})

    return router
```

---

### Шаг 4. Регистрация router в `main.py`

**Файл:** `src/smart_mcp_control_plane/main.py`

```python
from smart_mcp_control_plane.api.mcp_http_router import create_mcp_http_router

mcp_router = create_mcp_http_router(app_state)
app.include_router(mcp_router)
```

---

### Шаг 5. Background cleanup task

**Файл:** `src/smart_mcp_control_plane/main.py`

Добавить startup/shutdown hooks для periodic cleanup:

```python
import asyncio
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: start cleanup task
    cleanup_task = asyncio.create_task(_periodic_cleanup(app_state))
    yield
    # Shutdown: cancel cleanup task
    cleanup_task.cancel()

async def _periodic_cleanup(app_state: AppState, interval_seconds: int = 300):
    handler = ...  # get handler reference
    while True:
        await asyncio.sleep(interval_seconds)
        removed = await handler.cleanup_expired_sessions()
        if removed:
            logger.info(f"Cleaned up {removed} expired MCP sessions")
```

---

### Шаг 6. `notifications/initialized` — strict vs permissive mode

**Файл:** `src/smart_mcp_control_plane/api/mcp_http_handler.py`

```python
# В handle_post, после dispatch:
if method != "initialize" and method != "notifications/initialized" and method != "ping":
    if self.strict_init and session_id not in self._initialized_sessions:
        return 400, self._jsonrpc_error(
            request_id, -32600, "Session not initialized. Send notifications/initialized first."
        ), {}
```

**Конфиг:** `SMART_MCP_MCP_STRICT_INIT=true` (default).
Если `false` — разрешить `tools/list` и `tools/call` без `notifications/initialized`
для совместимости с клиентами, которые не отправляют этот notification.

---

### Шаг 7. Тесты

#### 7.1 Unit/Integration тесты

**Файл:** `tests/test_mcp_http.py`

| # | Тест | Ожидаемый результат |
|---|------|-------------------|
| 1 | `POST /mcp` с `initialize` | `200`, `Mcp-Session-Id` в header, capabilities в body |
| 2 | `POST /mcp` с `notifications/initialized` | `202`, no body |
| 3 | `POST /mcp` с `ping` | `200`, `{"result": {}}` |
| 4 | `POST /mcp` с `tools/list` (первый вызов) | `200`, `[getMoreContext]` |
| 5 | `POST /mcp` с `tools/list` (повторный, awaiting_context) | `200`, `[getMoreContext]` (тот же) |
| 6 | `POST /mcp` с `tools/call(getMoreContext)` | `200`, capsule created |
| 7 | `POST /mcp` с `tools/list` (после getMoreContext) | `200`, real tools from capsule |
| 8 | `POST /mcp` с `tools/call(planning.generate_architecture)` | `200`, tool result |
| 9 | `POST /mcp` с `tools/call(unknown_tool)` | `200`, JSON-RPC error |
| 10 | `POST /mcp` с `tools/call(hidden_tool)` | `200`, JSON-RPC error |
| 11 | `POST /mcp` без `Mcp-Session-Id` (не initialize) | `400` |
| 12 | `POST /mcp` с неверным `Content-Type` | `400` |
| 13 | `POST /mcp` с `tools/list` до `initialized` (strict mode) | `400` |
| 14 | `POST /mcp` с `resources/list` | `200`, `{"resources": []}` |
| 15 | `POST /mcp` с `prompts/list` | `200`, `{"prompts": []}` |
| 16 | `DELETE /mcp` с валидным session | `200` |
| 17 | `DELETE /mcp` без session | `400` |
| 18 | `DELETE /mcp` с неизвестным session | `404` |
| 19 | `DELETE /mcp` → subsequent `POST /mcp` с тем же session | `404` |
| 20 | `GET /mcp` | `405` |
| 21 | Concurrent `tools/list` + `tools/call` | No race conditions |
| 22 | `tools/list` после capsule expiry | Auto-reset, `[getMoreContext]` |
| 23 | `completion/complete` для `getMoreContext` + `context_request_id` | `200`, `[<current_request_id>]` если prefix совпадает |
| 24 | `completion/complete` для tool с `enum` в inputSchema | `200`, отфильтрованные enum values по prefix |
| 25 | `completion/complete` для неизвестного tool | `200`, пустой `values: []` |
| 26 | `completion/complete` с пустым `value` | `200`, все candidates без фильтрации |
| 27 | `completion/complete` для boolean аргумента | `200`, `["true", "false"]` |
| 28 | `initialize` response содержит `completions` capability | `capabilities.completions` present |
| 29 | `completion/complete` для tool вне current capsule | `200`, пустой `values: []` |
| 30 | `completion/complete` в `awaiting_context` для обычного tool | `200`, пустой `values: []` |
| 31 | cleanup skip locked session | expired session с активным lock не удаляется в текущем цикле |
| 32 | `DELETE /mcp` пишет audit event | session termination audit recorded |

Использовать `httpx.AsyncClient` + `httpx.ASGITransport` для async HTTP тестов.

#### 7.2 E2E тест

**Файл:** `tests/test_mcp_http_e2e.py`

Полный цикл с эмуляцией MCP клиента:

```
1. POST /mcp → initialize → get session_id, verify capabilities.completions
2. POST /mcp → notifications/initialized
3. POST /mcp → tools/list → [getMoreContext]
4. POST /mcp → completion/complete(getMoreContext, context_request_id) → [request_id]
5. POST /mcp → tools/call(getMoreContext, task_description)
6. POST /mcp → tools/list → [planning, iac, cost, ...]
7. POST /mcp → tools/call(cost.estimate_monthly)
8. DELETE /mcp → session terminated
9. POST /mcp → tools/list (old session) → 404
```

---

### Шаг 8. Обновление документации

**Файл:** `README.md`

Добавить секцию "MCP HTTP endpoint" после секции stdio подключения.

#### Конфиги клиентов

**Claude Code** (`.mcp.json`):
```json
{
  "mcpServers": {
    "smartmcp": {
      "type": "http",
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

**Codex** (`~/.codex/config.toml`):
```toml
[mcp_servers.smartmcp]
url = "http://localhost:8000/mcp"
```

**OpenCode** (`opencode.json`):
```jsonc
{
  "mcp": {
    "smartmcp": {
      "type": "local",
      "command": "python3",
      "args": ["tests/fixtures/smart_mcp_inspector_stdio_server.py"]
    }
  }
}
```
> Примечание: OpenCode HTTP transport compatibility требует проверки.
> Если `type: "sse"` или `type: "remote"` не работает с POST-only endpoint,
> используйте stdio adapter как fallback.

**KiloCode** (`kilo.json`):
```jsonc
{
  "mcp": {
    "smartmcp": {
      "type": "remote",
      "url": "http://localhost:8000/mcp",
      "enabled": true
    }
  }
}
```

#### Flow описание

```
Client                          Server
  │                                │
  │  POST /mcp (initialize)        │
  │ ─────────────────────────────► │
  │  ◄── 200 + Mcp-Session-Id ──  │
  │                                │
  │  POST /mcp (initialized)       │
  │ ─────────────────────────────► │
  │  ◄── 202 Accepted ──────────  │
  │                                │
  │  POST /mcp (tools/list)        │
  │ ─────────────────────────────► │
  │  ◄── [getMoreContext] ──────  │
  │                                │
  │  POST /mcp (tools/call)        │
  │  getMoreContext(task_desc)     │
  │ ─────────────────────────────► │
  │  ◄── capsule created ───────  │
  │                                │
  │  POST /mcp (tools/list)        │
  │ ─────────────────────────────► │
  │  ◄── [planning, iac, ...] ──  │
  │                                │
  │  POST /mcp (tools/call)        │
  │  planning.generate_architecture│
  │ ─────────────────────────────► │
  │  ◄── tool result ───────────  │
  │                                │
  │  DELETE /mcp                   │
  │ ─────────────────────────────► │
  │  ◄── 200 OK ────────────────  │
```

---

### Шаг 9. NGINX конфигурация для HTTPS

**Файл:** `docker/nginx/default.conf`

```nginx
location /mcp {
    proxy_pass http://backend:8000/mcp;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header Origin $http_origin;
    proxy_set_header Mcp-Session-Id $http_mcp_session_id;
    proxy_read_timeout 120s;
    client_max_body_size 1m;

    # Explicitly allow POST and DELETE only
    limit_except POST DELETE {
        deny all;
    }
}
```

---

## Порядок выполнения

| # | Шаг | Зависимости | Оценка |
|---|-----|-------------|--------|
| 1 | Шаг 1 (английские тексты) | — | 10 мин |
| 2 | Шаг 2 (McpHttpHandler) | Шаг 1 | 2-3 часа |
| 3 | Шаг 3 (router) | Шаг 2 | 30 мин |
| 4 | Шаг 4 (регистрация в main.py) | Шаг 3 | 10 мин |
| 5 | Шаг 5 (background cleanup) | Шаг 2 | 30 мин |
| 6 | Шаг 6 (strict/permissive init) | Шаг 2 | 20 мин |
| 7 | Шаг 7 (тесты) | Шаги 2-6 | 2-3 часа |
| 8 | Шаг 8 (документация) | Шаги 2-7 | 30 мин |
| 9 | Шаг 9 (nginx) | — | 15 мин |

**Итого:** ~6-8 часов.

---

## Файлы для создания

| # | Файл | Назначение |
|---|------|-----------|
| 1 | `src/smart_mcp_control_plane/api/mcp_http_handler.py` | JSON-RPC handler + session management |
| 2 | `src/smart_mcp_control_plane/api/mcp_http_router.py` | FastAPI router для POST/DELETE/GET /mcp |
| 3 | `tests/test_mcp_http.py` | Unit/integration тесты (32 теста) |
| 4 | `tests/test_mcp_http_e2e.py` | E2E тест полного цикла |

## Файлы для изменения

| # | Файл | Что изменить |
|---|------|-------------|
| 1 | `src/smart_mcp_control_plane/main.py` | Зарегистрировать router + lifespan cleanup |
| 2 | `src/smart_mcp_control_plane/services/tool_context_orchestrator.py` | Перевести `GET_MORE_CONTEXT_TOOL` + `clarification_prompt` на английский |
| 3 | `src/smart_mcp_control_plane/config.py` | Добавить `mcp_strict_init`, `mcp_session_ttl_minutes`, `mcp_idle_ttl_minutes` |
| 4 | `docker/nginx/default.conf` | Добавить location block для `/mcp` |
| 5 | `README.md` | Добавить документацию MCP HTTP endpoint |

---

## Риски и замечания

1. **Контекст запроса в `tools/list`.** Стандартный MCP `tools/list` не умеет
   передавать `context_request_id`. Используем состояние сессии на сервере.
   Это корректно, потому что сессия привязана к `Mcp-Session-Id`.

2. **Session isolation.** Сейчас все сессии работают с одним default workspace.
   Для MVP это ок. Multi-tenant изоляция — Phase 4.

3. **Синхронность `call_session_tool`.** В отличие от `complete_context_request`,
   вызов конкретного tool синхронный. Per-session lock предотвращает race
   conditions, но не решает проблему throughput. Для MVP терпимо.

4. **State persistence.** Всё в памяти (`InMemoryStore`). При перезагрузке
   backend все сессии теряются. Для dev/demo — ок. Для production нужен
   persistent store (Phase 4: MongoDB adapter).

5. **Без `GET /mcp` с SSE.** Клиенты, ожидающие SSE для получения
   server→client уведомлений, не получат их. `GET /mcp` возвращает `405`.
   Phase 2 добавит SSE support.

6. **OpenCode compatibility.** Не подтверждено, что OpenCode работает с
   POST-only HTTP endpoint. В документации указан stdio fallback.
   Требуется ручная проверка после реализации.

7. **Completion scope intentionally limited.** В Phase 1 completions не делают
   live discovery и не ходят во внешние MCP/cloud APIs. Это упрощает transport,
   снижает latency и исключает утечки visibility через autocomplete, но делает
   completions менее полезными для dynamic cloud identifiers.

8. **Cleanup reliability.** Background task может не успеть очиститься при
   hard kill. Для `InMemoryStore` это не проблема (данные и так теряются).
   Для persistent store нужен startup cleanup scan.
