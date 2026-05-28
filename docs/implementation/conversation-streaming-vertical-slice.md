# Vertical Slice: Conversation Persistence & Streaming Chat Endpoint

**Дата:** 28 мая 2026
**Статус:** implementation plan
**Основание:** TRD v0.1, UI Dev Plan, LLM Chat UX Report
**Target:** MVP+

---

## 1. Мотивация

Текущий backend SmartMCP реализует planning через единый `/api/control-plane/plan` endpoint, который синхронно возвращает `ToolCapsule + ArtifactBundle`. Это покрывает базовый flow, но не хватает:

1. Хранения истории диалогов пользователя с агентом (threads / messages).
2. Возможности вернуться к предыдущим planning run.
3. Streaming-ответов для длительных операций (intent classification -> routing -> IaC generation -> cost estimate -> security review).
4. Совместимости с assistant-ui runtime, который ожидает streaming message parts (text, tool-call, tool-result, etc.).

Этот vertical slice добавляет слой conversation persistence и streaming chat endpoint, сохраняя совместимость с существующим control plane.

---

## 2. Объём изменений

### 2.1. Новые файлы

| Файл | Назначение |
|---|---|
| `src/smart_mcp_control_plane/domain/conversation.py` | Pydantic-модели для разговоров |
| `src/smart_mcp_control_plane/services/conversation_repo.py` | Репозиторий разговоров |
| `src/smart_mcp_control_plane/services/chat_service.py` | Сервис потокового чата |
| `tests/test_conversation_repo.py` | Тесты репозитория |
| `tests/test_chat_api.py` | Тесты streaming API |

### 2.2. Изменяемые файлы

| Файл | Что меняется |
|---|---|
| `src/smart_mcp_control_plane/domain/models.py` | Добавляются связанные поля (в capsule, audit) |
| `src/smart_mcp_control_plane/services/store.py` | Добавляется `threads`, `messages`, `attachments` в `InMemoryStore` |
| `src/smart_mcp_control_plane/services/control_plane.py` | Планирование связывается с thread/messages |
| `src/smart_mcp_control_plane/services/bootstrap.py` | В `AppState` добавляется `chat_service` |
| `src/smart_mcp_control_plane/api/router.py` | Добавляются thread/messages/stream endpoints |
| `src/smart_mcp_control_plane/api/schemas.py` | Добавляются request/response DTO |
| `src/smart_mcp_control_plane/config.py` | Добавляются `mongo_url`, `mongo_db_name`, `stream_chunk_size` |
| `src/smart_mcp_control_plane/main.py` | Монтируется streaming router |
| `pyproject.toml` | Добавляются `motor` и `sse-starlette` зависимости |
| `tests/conftest.py` | Добавляются фикстуры для conversation |
| `tests/test_api.py` | Добавляются тесты на новый endpoints |

### 2.3. Документация

| Файл | Что меняется |
|---|---|
| `docs/TRD_Smart_MCP_Cloud_Control_Plane_TRD.md` | Раздел 6.15 Conversation Persistence, раздел 6.16 Streaming Chat Endpoint |
| `docs/UI_Dev_plan_1779902732056-crisp-panda.md` | Раздел Thread History, раздел Streaming Runtime, обновление acceptance criteria |
| `docs/US_Smart_MCP_User_Stories_Development_Plan_ru.md` | Epic 13: Conversation Layer |

---

## 3. Domain Model

### 3.1. `ConversationThread`

```python
class ConversationThreadStatus(str, Enum):
    active = "active"
    archived = "archived"
    deleted = "deleted"


class ConversationThread(BaseEntity):
    organization_id: str
    workspace_id: str
    user_id: str
    agent_id: str
    title: str = "New run"
    status: ConversationThreadStatus = ConversationThreadStatus.active
    source: str = "assistant_ui"
    latest_message_at: datetime = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)
```

### 3.2. `ConversationMessage`

```python
class MessageRole(str, Enum):
    user = "user"
    assistant = "assistant"
    tool = "tool"
    system = "system"


class MessageStatus(str, Enum):
    pending = "pending"
    streaming = "streaming"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class ConversationMessage(BaseEntity):
    thread_id: str
    organization_id: str
    workspace_id: str
    user_id: str
    agent_id: str
    role: MessageRole
    content_parts: list[MessageContentPart] = Field(default_factory=list)
    text_summary: str = ""
    status: MessageStatus = MessageStatus.pending
    parent_message_id: str | None = None
    branch_id: str | None = None
    sequence_number: int = 0
    completed_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
```

### 3.3. `MessageContentPart`

```python
class ContentPartType(str, Enum):
    text = "text"
    tool_call = "tool_call"
    tool_result = "tool_result"
    artifact_ref = "artifact_ref"
    approval_ref = "approval_ref"
    audit_ref = "audit_ref"
    capsule_ref = "capsule_ref"
    error = "error"
    status = "system_status"


class MessageContentPart(BaseModel):
    type: ContentPartType
    text: str = ""
    tool_name: str | None = None
    tool_call_id: str | None = None
    artifact_id: str | None = None
    approval_id: str | None = None
    capsule_id: str | None = None
    audit_event_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    status: str = ""
```

### 3.4. `StreamEvent`

Для SSE streaming:

```python
class StreamEventType(str, Enum):
    text_delta = "text_delta"
    tool_call_start = "tool_call_start"
    tool_call_delta = "tool_call_delta"
    tool_result = "tool_result"
    artifact_ref = "artifact_ref"
    capsule_ref = "capsule_ref"
    approval_ref = "approval_ref"
    error = "error"
    done = "done"


class StreamEvent(BaseModel):
    event: StreamEventType
    message_id: str
    thread_id: str
    data: dict[str, Any] = Field(default_factory=dict)
    text: str = ""
    tool_name: str = ""
    tool_call_id: str = ""
    sequence: int = 0
```

---

## 4. API Contracts

### 4.1. Thread management

```http
# Создать новый thread
POST /api/threads
Request: { "title": "string" (optional), "source": "string" (optional) }
Response: { "thread": ConversationThread }

# Список threads пользователя
GET /api/threads?workspace_id=&status=active&limit=20&offset=0
Response: { "items": [ConversationThread], "total": int }

# Получить thread с сообщениями
GET /api/threads/{thread_id}?include_messages=true
Response: { "thread": ConversationThread, "messages": [ConversationMessage] (optional) }

# Обновить thread (rename, archive)
PATCH /api/threads/{thread_id}
Request: { "title": "string" (optional), "status": "archived" (optional) }
Response: { "thread": ConversationThread }

# Удалить thread (soft delete)
DELETE /api/threads/{thread_id}
Response: { "status": "deleted" }
```

### 4.2. Message retrieval

```http
# Сообщения thread
GET /api/threads/{thread_id}/messages?offset=0&limit=50
Response: { "items": [ConversationMessage], "total": int }
```

### 4.3. Streaming chat endpoint

Основной streaming endpoint:

```http
POST /api/chat/stream
Content-Type: application/json
Accept: text/event-stream

Request:
{
  "prompt": "Deploy FastAPI + Postgres + Redis + S3 uploads on AWS under $300/month",
  "thread_id": "string" (optional, reuse existing),
  "session_id": "string" (optional, generated if absent)
}

Response: text/event-stream
```

**Поток событий (Server-Sent Events):**

```
event: text_delta
data: {"message_id":"...","thread_id":"...","text":"Проанализирую запрос...","sequence":0}

event: text_delta
data: {"message_id":"...","thread_id":"...","text":"Архитектура: SaaS web app, AWS, plan-only","sequence":1}

event: tool_call_start
data: {"message_id":"...","thread_id":"...","tool_name":"planning.generate_architecture","tool_call_id":"call-1","sequence":2}

event: text_delta
data: {"message_id":"...","thread_id":"...","text":"Генерирую architecture decision record...","sequence":3}

event: capsule_ref
data: {"message_id":"...","thread_id":"...","data":{"capsuleId":"...","selectedToolCount":5,"hiddenToolCount":2,"ttlMinutes":30},"sequence":4}

event: artifact_ref
data: {"message_id":"...","thread_id":"...","data":{"artifactId":"...","workloadType":"saas_web_app","costRange":"$165-245/month"},"sequence":5}

event: tool_result
data: {"message_id":"...","thread_id":"...","tool_name":"planning.generate_architecture","tool_call_id":"call-1","data":{"adrSummary":"..."},"sequence":6}

event: tool_call_start
data: {"message_id":"...","thread_id":"...","tool_name":"iac.generate_terraform","tool_call_id":"call-2","sequence":7}

event: tool_result
data: {"message_id":"...","thread_id":"...","tool_name":"iac.generate_terraform","tool_call_id":"call-2","data":{"validationStatus":"passed"},"sequence":8}

event: tool_call_start
data: {"message_id":"...","thread_id":"...","tool_name":"cost.estimate_monthly","tool_call_id":"call-3","sequence":9}

event: tool_result
data: {"message_id":"...","thread_id":"...","tool_name":"cost.estimate_monthly","tool_call_id":"call-3","data":{"monthlyEstimateLow":165,"monthlyEstimateHigh":245},"sequence":10}

event: tool_call_start
data: {"message_id":"...","thread_id":"...","tool_name":"security.review_plan","tool_call_id":"call-4","sequence":11}

event: tool_result
data: {"message_id":"...","thread_id":"...","tool_name":"security.review_plan","tool_call_id":"call-4","data":{"findingCount":1},"sequence":12}

event: text_delta
data: {"message_id":"...","thread_id":"...","text":"План готов. Terraform, cost и security outputs сгенерированы.","sequence":13}

event: done
data: {"message_id":"...","thread_id":"...","data":{"capsuleId":"...","artifactId":"...","totalToolCalls":4},"sequence":14}
```

### 4.4. Совместимость с текущим planning endpoint

Существующий `POST /api/control-plane/plan` остаётся без изменений для обратной совместимости. При вызове он:

1. Создаёт новый thread (если не передан `thread_id`).
2. Сохраняет user message.
3. Выполняет планирование.
4. Сохраняет assistant message с content parts.
5. Возвращает capsule + artifact (как сейчас).

Новое поле в `PlanRequest`:

```python
class PlanRequest(BaseModel):
    prompt: str
    session_id: str = Field(default="default-session")
    thread_id: str | None = None
```

---

## 5. Streaming Implementation

### 5.1. Архитектура

Для streaming используется SSE (Server-Sent Events) через `sse-starlette`:

```text
Browser (assistant-ui)
  | EventSource / fetch + ReadableStream
  v
FastAPI SSE endpoint /api/chat/stream
  |
  v
ChatService.stream_plan()
  |
  +-- 1. Create/find thread
  +-- 2. Save user message
  +-- 3. Create assistant message placeholder
  +-- 4. Stream text_delta: "Analyzing request..."
  +-- 5. IntentClassifier.classify()
  +-- 6. Stream text_delta: "Intent: architecture_planning..."
  +-- 7. Stream capsule_ref (selected tools, hidden tools)
  +-- 8. Stream tool_call_start + tool_result per tool
  +-- 9. Stream artifact_ref
  +-- 10. Stream text_delta: summary + next actions
  +-- 11. Finalize assistant message
  +-- 12. Stream done event
```

### 5.2. `ChatService.stream_plan`

```python
async def stream_plan(
    self,
    prompt: str,
    thread_id: str | None = None,
    session_id: str = "default-session",
) -> AsyncGenerator[StreamEvent, None]:
    thread = self.conversation_repo.get_or_create_thread(...)
    user_msg = self.conversation_repo.append_user_message(thread, prompt)
    assistant_msg = self.conversation_repo.append_assistant_message(thread)
    yield StreamEvent(event=StreamEventType.text_delta, text="Анализирую запрос...", message_id=assistant_msg.id, thread_id=thread.id)
    intent = self.intent_classifier.classify(prompt)
    yield StreamEvent(event=StreamEventType.text_delta, text=f"Intent: {intent.intent}, {intent.workload_type}", ...)
    selected_tools, hidden_tools = self.router.route(...)
    capsule = self._create_capsule(...)
    yield StreamEvent(event=StreamEventType.capsule_ref, data={"capsuleId": capsule.id, ...}, ...)
    artifact = self.artifact_generator.generate(...)
    yield StreamEvent(event=StreamEventType.artifact_ref, data={"artifactId": artifact.id, ...}, ...)
    for tool in selected_tools:
        yield StreamEvent(event=StreamEventType.tool_call_start, tool_name=tool.name, ...)
        tool_output = self._execute_tool(tool, ...)
        yield StreamEvent(event=StreamEventType.tool_result, tool_name=tool.name, data=tool_output.model_dump(), ...)
    yield StreamEvent(event=StreamEventType.text_delta, text="План готов. Terraform, cost и security outputs доступны.", ...)
    assistant_msg.content_parts = [...]
    assistant_msg.status = MessageStatus.completed
    self.conversation_repo.update_message(assistant_msg)
    yield StreamEvent(event=StreamEventType.done, data={"capsuleId": capsule.id, "artifactId": artifact.id}, ...)
```

### 5.3. FastAPI endpoint

```python
@sse_router.post("/api/chat/stream")
async def chat_stream(payload: ChatStreamRequest, app_state: AppState = Depends(get_app_state)):
    async def event_generator():
        async for event in app_state.chat_service.stream_plan(
            prompt=payload.prompt,
            thread_id=payload.thread_id,
            session_id=payload.session_id,
        ):
            yield {
                "event": event.event.value,
                "data": event.model_dump_json(),
            }
    return EventSourceResponse(event_generator())
```

---

## 6. Conversation Repository

### 6.1. Interface

```python
class ConversationRepository(ABC):
    @abstractmethod
    async def create_thread(self, thread: ConversationThread) -> ConversationThread: ...
    @abstractmethod
    async def get_thread(self, thread_id: str) -> ConversationThread | None: ...
    @abstractmethod
    async def list_threads(self, workspace_id: str, user_id: str, status: str | None, limit: int, offset: int) -> tuple[list[ConversationThread], int]: ...
    @abstractmethod
    async def update_thread(self, thread_id: str, **kwargs) -> ConversationThread | None: ...
    @abstractmethod
    async def archive_thread(self, thread_id: str) -> ConversationThread | None: ...
    @abstractmethod
    async def append_message(self, thread_id: str, message: ConversationMessage) -> ConversationMessage: ...
    @abstractmethod
    async def update_message(self, message_id: str, **kwargs) -> ConversationMessage | None: ...
    @abstractmethod
    async def list_messages(self, thread_id: str, offset: int, limit: int) -> tuple[list[ConversationMessage], int]: ...
    @abstractmethod
    async def delete_thread(self, thread_id: str) -> bool: ...
```

### 6.2. InMemory Implementation

```python
class InMemoryConversationRepo(ConversationRepository):
    def __init__(self, store: InMemoryStore) -> None:
        self.store = store

    async def create_thread(self, thread: ConversationThread) -> ConversationThread:
        self.store.threads[thread.id] = thread
        return thread
    # ... etc
```

### 6.3. MongoDB Implementation (P1)

```python
class MongoConversationRepo(ConversationRepository):
    def __init__(self, db: AsyncIOMotorDatabase) -> None:
        self.threads = db["conversation_threads"]
        self.messages = db["conversation_messages"]
        self.attachments = db["conversation_attachments"]
    # ...
```

Мидлвара lifetime:

```python
# main.py
@app.on_event("startup")
async def startup():
    app.state.mongo_client = AsyncIOMotorClient(settings.mongo_url)
    app.state.mongo_db = app.state.mongo_client[settings.mongo_db_name]

@app.on_event("shutdown")
async def shutdown():
    app.state.mongo_client.close()
```

---

## 7. Dependency Changes

### 7.1. `pyproject.toml`

```toml
dependencies = [
  "fastapi>=0.115.0,<1.0.0",
  "pydantic>=2.8.0,<3.0.0",
  "pydantic-settings>=2.3.0,<3.0.0",
  "uvicorn>=0.30.0,<1.0.0",
  "motor>=3.6.0,<4.0.0",           # добавить
  "sse-starlette>=2.1.0,<3.0.0",    # добавить
]
```

### 7.2. `docker-compose.dev.yml`

Добавить MongoDB если ещё нет:

```yaml
services:
  mongo:
    image: mongo:7
    ports: ["27017:27017"]
    volumes: ["mongodata:/data/db"]
  api:
    build: .
    ports: ["8000:8000"]
    environment:
      SMART_MCP_MONGO_URL: "mongodb://mongo:27017"
      SMART_MCP_MONGO_DB_NAME: "smart_mcp_dev"
    depends_on: [mongo]
volumes:
  mongodata:
```

---

## 8. Configuration

В `config.py`:

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SMART_MCP_", extra="ignore")

    app_name: str = "Smart MCP Cloud Control Plane"
    policy_mode: str = "plan_only"
    capsule_ttl_minutes: int = Field(default=30, ge=5, le=240)
    default_balance: int = Field(default=500, ge=0)
    stream_chunk_size: int = Field(default=256, ge=64, le=8192)
    thread_max_messages: int = Field(default=200, ge=10, le=1000)
    conversation_retention_days: int = Field(default=30, ge=1, le=3650)
    # MongoDB settings
    mongo_url: str = "mongodb://localhost:27017"
    mongo_db_name: str = "smart_mcp_dev"
    # Feature flags
    use_mongo_persistence: bool = False
    enable_streaming_chat: bool = True
```

---

## 9. Изменения в существующем `ControlPlaneService`

### 9.1. Добавление `ConversationRepository`

```python
class ControlPlaneService:
    def __init__(
        self,
        *,
        store: InMemoryStore,
        conversation_repo: ConversationRepository,  # новый параметр
        intent_classifier: IntentClassifier,
        router: SmartToolRouter,
        artifact_generator: ArtifactGenerator,
        capsule_ttl_minutes: int,
        default_workspace_id: str,
        default_user_id: str,
        default_agent_id: str,
        default_organization_id: str,
    ) -> None:
        ...
        self.conversation_repo = conversation_repo
```

### 9.2. Метод `plan_with_thread`

```python
async def plan_with_thread(
    self, prompt: str, session_id: str, thread_id: str | None = None
) -> tuple[ConversationThread, ConversationMessage, ConversationMessage, ToolCapsule, ArtifactBundle]:
    thread = await self.conversation_repo.get_or_create_thread(
        thread_id=thread_id,
        workspace_id=self.default_workspace_id,
        user_id=self.default_user_id,
        agent_id=self.default_agent_id,
        organization_id=self.default_organization_id,
    )
    user_msg = await self.conversation_repo.append_user_message(thread, prompt)
    assistant_msg = await self.conversation_repo.create_pending_assistant_message(thread)
    # ... existing planning logic ...
    assistant_msg.content_parts = [
        MessageContentPart(type=ContentPartType.text, text=f"Intent: {intent.intent}, {intent.workload_type}"),
        MessageContentPart(type=ContentPartType.capsule_ref, capsule_id=capsule.id),
        MessageContentPart(type=ContentPartType.artifact_ref, artifact_id=artifact.id),
        MessageContentPart(type=ContentPartType.audit_ref, audit_event_id=audit_event.id),
    ]
    assistant_msg.status = MessageStatus.completed
    assistant_msg.completed_at = utc_now()
    await self.conversation_repo.update_message(assistant_msg)
    return thread, user_msg, assistant_msg, capsule, artifact
```

---

## 10. Frontend Integration

### 10.1. Assistant-ui streaming runtime

Текущий UI Dev Plan описывает custom runtime adapter. После появления `/api/chat/stream` frontend получает возможность:

```typescript
// features/assistant-run/streaming-runtime.ts

async function* streamChat(prompt: string, threadId?: string): AsyncGenerator<StreamEvent> {
  const response = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", "Accept": "text/event-stream" },
    body: JSON.stringify({ prompt, thread_id: threadId }),
  });
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";
    for (const line of lines) {
      if (line.startsWith("event: ") || line.startsWith("data: ")) {
        // parse SSE and yield StreamEvent
      }
    }
  }
}
```

### 10.2. Thread list UI

В navigation добавляется:

```text
Agent Run
  +-- New run
  +-- Recent runs (список последних threads)
      +-- "Plan SaaS web app" — 2 min ago
      +-- "Analyze AWS bill spike" — 1 hour ago
      +-- "Security review PR #42" — yesterday
```

### 10.3. Resume предыдущего run

При клике на thread:

1. Загружаются messages через `GET /api/threads/{id}/messages`.
2. assistant-ui восстанавливает thread surface.
3. Пользователь видит предыдущий диалог.
4. Можно продолжить диалог через streaming endpoint с тем же `thread_id`.

---

## 11. Тесты

### 11.1. Unit tests

```text
tests/test_conversation_repo.py
  - test_create_thread
  - test_list_threads
  - test_archive_thread
  - test_soft_delete_thread
  - test_append_message
  - test_list_messages
  - test_message_sequence_numbers
  - test_role_validation
  - test_message_status_transitions
  - test_redaction_before_storage
```

### 11.2. Streaming API tests

```text
tests/test_chat_api.py
  - test_stream_creates_thread_and_messages
  - test_stream_returns_sse_events
  - test_stream_on_existing_thread_appends_messages
  - test_stream_event_order (text_delta -> capsule_ref -> tool_call -> done)
  - test_stream_error_when_balance_insufficient
  - test_stream_error_when_prompt_empty
  - test_stream_preserves_user_prompt_on_tool_error
  - test_stream_done_event_contains_capsule_and_artifact_ids
```

### 11.3. Integration tests

```text
tests/test_api.py (дополнить)
  - test_plan_with_thread_creates_messages
  - test_thread_list_after_plan
  - test_thread_messages_after_plan
  - test_resume_thread_with_new_prompt
  - test_archived_thread_not_in_default_list
  - test_cross_workspace_thread_isolation
```

---

## 12. Sequence: порядок реализации

### Шаг 1. Domain модели

1. Создать `domain/conversation.py` с `ConversationThread`, `ConversationMessage`, `MessageContentPart`, `StreamEvent`.
2. Добавить `thread_id`, `parent_message_id` в существующие `AuditEvent` (через metadata).
3. Проверить, что модели сериализуются через Pydantic.

### Шаг 2. InMemory хранилище

1. Расширить `InMemoryStore`:
   ```python
   threads: dict[str, ConversationThread]
   messages: dict[str, ConversationMessage]
   attachments: dict[str, ConversationAttachment]
   ```
2. Реализовать `InMemoryConversationRepo`.
3. Протестировать репозиторий.

### Шаг 3. SSE endpoint

1. Добавить `sse-starlette` в зависимости.
2. Создать `ChatService` с `stream_plan()`.
3. Добавить `POST /api/chat/stream` endpoint.
4. Протестировать SSE events.

### Шаг 4. Thread API

1. Добавить endpoints:
   - `POST /api/threads`
   - `GET /api/threads`
   - `GET /api/threads/{id}`
   - `PATCH /api/threads/{id}`
   - `DELETE /api/threads/{id}`
   - `GET /api/threads/{id}/messages`
2. Протестировать CRUD.

### Шаг 5. Интеграция с planning

1. Расширить `ControlPlaneService` методом `plan_with_thread`.
2. Модифицировать `POST /api/control-plane/plan` — принимать `thread_id`, сохранять messages.
3. Обновить тесты.

### Шаг 6. Frontend (P1)

1. Thread list UI.
2. Streaming runtime adapter.
3. Resume thread flow.

### Шаг 7. MongoDB persistence (P1)

1. `MongoConversationRepo`.
2. Индексы.
3. `docker-compose.dev.yml`.

### Шаг 8. Retention (P2)

1. TTL индекс на `created_at`.
2. Background job для hard delete.
3. Redaction pipeline.

---

## 13. Риски

| Риск | Mitigation |
|---|---|
| SSE не поддерживается некоторыми прокси/CDN | Документировать, что streaming через SSE требует прямой прокси без буферизации |
| assistant-ui ожидает WebSocket, а не SSE | Начать с SSE, при необходимости добавить WS adapter позже |
| InMemory repo теряет данные при рестарте | MVP допустимо, MongoDB persistence как P1 |
| Конкурирующие записи в messages | Использовать атомарные операции в MongoDB; для InMemory использовать lock на thread |
| Большой thread замедляет загрузку | Pagination сообщений по 50; TTL retention |

---

## 14. Definition of Done

1. Domain модели `ConversationThread`, `ConversationMessage`, `MessageContentPart`, `StreamEvent` определены.
2. `InMemoryConversationRepo` реализован и протестирован.
3. `POST /api/chat/stream` возвращает валидные SSE события.
4. `POST /api/threads`, `GET /api/threads`, `GET /api/threads/{id}`, `GET /api/threads/{id}/messages` работают.
5. `POST /api/control-plane/plan` сохраняет thread и messages при передаче `thread_id`.
6. Все тесты проходят (unit + integration + streaming).
7. Документация обновлена (TRD, UI Dev Plan, US Plan).
8. `pyproject.toml` и `docker-compose.dev.yml` обновлены.
