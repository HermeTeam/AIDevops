# Smart MCP Cloud Control Plane

Репозиторий содержит первый backend vertical slice для `Smart MCP Cloud Control Plane` по BRD/PRD/TRD и плану user stories.

Реализованный срез:

- `FastAPI` API для `AWS-first`, `plan-only`, `review-first` сценария.
- Intent classification для запроса пользователя.
- Deterministic policy filtering и hidden dangerous tools.
- Session-specific `Tool Capsule` с TTL.
- MCP-подобные endpoints `tools/list` и `tools/call`.
- Генерация plan-only artifact bundle: ADR summary, Terraform, cost estimate, security findings.
- Audit trail, approval-as-governance state, billing skeleton.

## Каталог MCP серверов

В каталоге `allmcps/` сейчас собраны провайдерские реестры для AWS, Google Cloud, Azure, Alibaba Cloud, DigitalOcean и Hetzner.

Текущее покрытие:

- **158 MCP servers** всего;
- **14 related components** (registry/docs/plugins/ecosystem references);
- по провайдерам:
  - AWS — `62`
  - Google Cloud — `55`
  - Alibaba Cloud — `11`
  - Azure — `5`
  - DigitalOcean — `21`
  - Hetzner — `4`

### Оценка покрытия API / tool functions

Точное число функций посчитать детерминированно нельзя, потому что не все remote MCP servers публикуют полный tool inventory в одном месте, а часть серверов перекрывает друг друга по операциям. Но по текущим каталогам можно считать, что они покрывают **как минимум ~1200 MCP-exposed API/tool functions**, а реалистичная оценка общего surface area — **порядка 1200–2500 операций**.

Это включает:

- сотни операций в `Azure MCP Server` (`200+ tools` по upstream README);
- крупные мультисервисные каталоги AWS, Google Cloud и Alibaba Cloud;
- tens-of-thousands OpenAPI surface у managed `Alibaba Cloud OpenAPI MCP Server Core`;
- `147 tools` в одном только `lazyants/hetzner-mcp-server`;
- десятки сервисных endpoint'ов DigitalOcean с отдельными toolsets на каждый продукт.

## Стек

- Python 3.12+
- FastAPI
- Pydantic v2
- In-memory persistence for local development and tests
- MongoDB local container scaffold in `docker-compose.dev.yml` for future adapter work
- Frontend: Vite, React, TypeScript, assistant-ui, TanStack Query

## Быстрый старт

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
uvicorn smart_mcp_control_plane.main:app --reload
```

API будет доступен на `http://127.0.0.1:62776`.

OpenAPI: `http://127.0.0.1:62776/docs`

## Тесты

```bash
pytest
```

### Тестирование через MCP Inspector CLI

Автоматизированный integration suite использует официальный `modelcontextprotocol/inspector` в CLI-режиме и тестовый stdio MCP-adapter `tests/fixtures/smart_mcp_inspector_stdio_server.py`.

Покрываются сценарии:

- `tools/list` для policy-filtered Tool Capsule;
- успешный `tools/call` для разрешённых tools;
- policy error для hidden tools.

Требования:

- Node.js с `npx`;
- первый запуск скачивает официальный пакет `@modelcontextprotocol/inspector`.

Запуск:

```bash
SMART_MCP_RUN_INSPECTOR_TESTS=1 pytest -m inspector
```

По умолчанию эти тесты пропускаются, чтобы обычный `pytest` не зависел от Node.js и сетевой установки npm-пакета.

### Ручное тестирование через MCP Inspector UI

Для интерактивной проверки Smart-MCP можно поднять тот же тестовый stdio MCP-adapter в UI Inspector.

Запуск Inspector из терминала:

```bash
npx @modelcontextprotocol/inspector .venv/bin/python3 tests/fixtures/smart_mcp_inspector_stdio_server.py
```

После запуска откройте UI Inspector в браузере.

Если сервер настраивается через форму Inspector вручную, заполните поля **точно** так:

```
┌─────────────────────────────────────────────────────────┐
│  Transport Type:  [ stdio                          ▼ ]  │
│  Command:         [ python3                           ]  │
│  Arguments:       [ tests/fixtures/smart_mcp_inspector… ]  │
└─────────────────────────────────────────────────────────┘
```

| Поле | Значение | Что НЕ указывать |
|---|---|---|
| **Transport Type** | `stdio` | SSE, Streamable HTTP |
| **Command** | `python3` | `tools/list`, `tools/call`, путь к скрипту |
| **Arguments** | `tests/fixtures/smart_mcp_inspector_stdio_server.py` | флаги, методы MCP |

> ⚠️ **Частая ошибка:** если в поле **Command** указать `tools/list` или любой другой MCP-метод,
> Inspector попытается выполнить его как системную команду и выдаст:
> ```
> Error in /stdio route: Error: spawn tools/list ENOENT
> ```
> Это означает, что stdio-команда сконфигурирована неверно. В поле **Command** должен быть
> только интерпретатор (`python`, `node`, `uvx` и т.д.), а не MCP-метод.

Через вкладки Inspector можно проверить:

- **Tools** — состав доступных tools, отсутствие `aws.apply_terraform` и `aws.delete_resource`;
- **Tool call** — выполнение `planning.generate_architecture`, `cost.estimate_monthly`, `security.review_plan`;
- **Policy behavior** — попытку вызова hidden tool и возврат детерминированной policy error;
- **Structured output** — наличие `status`, `summary`, `data`, `policy_decision` в ответе tool call.

Рекомендуемый ручной smoke flow:

1. Запустить Inspector UI.
2. Подключить `python3 tests/fixtures/smart_mcp_inspector_stdio_server.py` как stdio server.
3. Убедиться, что в списке tools видны только безопасные plan/read tools.
4. Вызвать `cost.estimate_monthly` и проверить structured result.
5. Попробовать вызвать `aws.apply_terraform` и убедиться, что Inspector показывает policy error `hidden_tool`.

## Подключение SmartMCP как MCP server в Claude Code, Codex, OpenCode и KiloCode

Аудитория этого раздела — разработчики, которые хотят подключить текущий vertical slice SmartMCP к локальному AI coding client без написания отдельного bridge.

На текущем этапе в репозитории есть готовый **локальный stdio MCP-adapter**:

- `tests/fixtures/smart_mcp_inspector_stdio_server.py`

Этот адаптер:

- поднимает SmartMCP in-process;
- создаёт тестовую Tool Capsule для `PLAN_PROMPT`;
- публикует SmartMCP tools через стандартный MCP `stdio` transport;
- дополнительно отдаёт служебные tools `mcp.list_servers`, `mcp.connect_server`, `mcp.list_connected_tools`.

> Важно: в репозитории теперь есть MCP HTTP endpoint на `POST /mcp` и `DELETE /mcp` для завершения сессии. Локальный `stdio` adapter остаётся самым надёжным fallback-вариантом для разработки и для клиентов, которым нужен полноценный `GET /mcp` + SSE streamable transport, не входящий в текущую Phase 1 реализацию.

### Общие prerequisites

Из корня репозитория:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
```

Для конфигов ниже надёжнее использовать **абсолютные пути**:

- Python: `/512-2/Smart-MCP/.venv/bin/python`
- Adapter script: `/512-2/Smart-MCP/tests/fixtures/smart_mcp_inspector_stdio_server.py`

Если `claude`, `codex`, `opencode` или `kilo` запускаются не из активированного virtualenv, это избавляет от ошибок вида `spawn ... ENOENT` или `ModuleNotFoundError`.

### Claude Code

Самый простой вариант — project-scoped `.mcp.json` в корне репозитория:

```json
{
  "mcpServers": {
    "smartmcp": {
      "type": "stdio",
      "command": "/512-2/Smart-MCP/.venv/bin/python",
      "args": [
        "/512-2/Smart-MCP/tests/fixtures/smart_mcp_inspector_stdio_server.py"
      ]
    }
  }
}
```

Альтернатива через CLI:

```bash
claude mcp add --transport stdio smartmcp -- \
  /512-2/Smart-MCP/.venv/bin/python \
  /512-2/Smart-MCP/tests/fixtures/smart_mcp_inspector_stdio_server.py
```

После этого внутри Claude Code проверьте сервер через `/mcp`.

### Codex

Добавьте сервер в `~/.codex/config.toml`:

```toml
[mcp_servers.smartmcp]
command = "/512-2/Smart-MCP/.venv/bin/python"
args = ["/512-2/Smart-MCP/tests/fixtures/smart_mcp_inspector_stdio_server.py"]
```

Если нужен отдельный Python path или переменные окружения, их можно добавить рядом:

```toml
[mcp_servers.smartmcp.env]
PYTHONPATH = "/512-2/Smart-MCP/src"
```

### OpenCode

Добавьте MCP server в `opencode.json` проекта или в глобальный `~/.config/opencode/opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "smartmcp": {
      "type": "local",
      "command": "/512-2/Smart-MCP/.venv/bin/python",
      "args": [
        "/512-2/Smart-MCP/tests/fixtures/smart_mcp_inspector_stdio_server.py"
      ]
    }
  }
}
```

Если в проекте уже есть `opencode.json`, достаточно добавить в него секцию `mcp`.

### KiloCode

Добавьте MCP server в `kilo.json`, `.kilo/kilo.json` или глобальный `~/.config/kilo/kilo.json`:

```json
{
  "$schema": "https://app.kilo.ai/config.json",
  "mcp": {
    "smartmcp": {
      "type": "local",
      "command": [
        "/512-2/Smart-MCP/.venv/bin/python",
        "/512-2/Smart-MCP/tests/fixtures/smart_mcp_inspector_stdio_server.py"
      ],
      "enabled": true
    }
  }
}
```

После перезапуска сессии сервер появится в списке MCPs; при необходимости его можно включить/выключить через `/mcps`.

### Что проверить после подключения

В любом из клиентов полезно сделать один и тот же smoke test:

1. Убедиться, что сервер `smartmcp` успешно подключился.
2. Проверить, что видны tools `planning.generate_architecture`, `cost.estimate_monthly`, `security.review_plan`.
3. Вызвать `mcp.list_servers`, чтобы увидеть каталог встроенных MCP servers.
4. Вызвать `cost.estimate_monthly` с тестовыми аргументами и проверить structured output.
5. При необходимости подключить внешний каталоговый сервер через `mcp.connect_server`.

Если клиент не видит tools, первым делом проверьте:

- что зависимости установлены через `pip install -e .[dev]`;
- что указан корректный путь к Python из `.venv`;
- что путь к `tests/fixtures/smart_mcp_inspector_stdio_server.py` указан абсолютно;
- что клиент действительно запустил `stdio` process, а не пытается интерпретировать MCP method как shell command.

## MCP HTTP / Streamable Endpoint

SmartMCP теперь публикует MCP-совместимый HTTP endpoint:

- `POST /mcp`
- `DELETE /mcp`

Текущий scope:

- поддерживается: `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, `completion/complete`, `resources/list`, `prompts/list`;
- поддерживается lifecycle через `Mcp-Session-Id` + `DELETE /mcp` для завершения сессии;
- пока не поддерживается: `GET /mcp` с SSE, server-initiated notifications, progress streaming.

### Запуск backend

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
uvicorn smart_mcp_control_plane.main:app --reload
```

Endpoint будет доступен по адресу:

```text
http://127.0.0.1:62776/mcp
```

### Claude Code через HTTP

```json
{
  "mcpServers": {
    "smartmcp": {
      "type": "http",
      "url": "http://127.0.0.1:62776/mcp"
    }
  }
}
```

### Codex через HTTP

```toml
[mcp_servers.smartmcp]
url = "http://127.0.0.1:62776/mcp"
```

### OpenCode

Совместимость OpenCode с текущим POST-only MCP HTTP transport ещё требует проверки. Пока это не подтверждено, предпочтительно использовать `stdio`-конфигурацию из раздела выше.

### KiloCode через HTTP

```jsonc
{
  "$schema": "https://app.kilo.ai/config.json",
  "mcp": {
    "smartmcp": {
      "type": "remote",
      "url": "http://127.0.0.1:62776/mcp",
      "enabled": true
    }
  }
}
```

### MCP session flow

SmartMCP теперь поддерживает два режима клиента:

- **Mode A: динамический список MCP tools** — клиент повторно вызывает `tools/list` после `getMoreContext` и напрямую использует появившиеся tools из Tool Capsule.
- **Mode B: fallback для статического registry клиента** — клиент не обновляет registry динамически и продолжает работу через `capsule.list_tools` и `capsule.call_tool`.

Канонические имена bridge tools: `capsule.list_tools` и `capsule.call_tool`.
Для совместимости со старыми client wrappers SmartMCP также принимает alias-имена `capsulelist_tools` и `capsulecall_tool` во входящих `tools/call` запросах.

1. `POST /mcp` с методом `initialize`
2. Прочитать `Mcp-Session-Id` из response headers
3. `POST /mcp` с методом `notifications/initialized` и тем же `Mcp-Session-Id`
4. `POST /mcp` с методом `tools/list`, чтобы получить session-control tools: `getMoreContext`, `capsule.list_tools`, `capsule.call_tool`
5. Опционально вызвать `completion/complete` для `getMoreContext.context_request_id`
6. `POST /mcp` с методом `tools/call` для `getMoreContext`
   - этот вызов создаёт не только Tool Capsule, но и plan-only artifact bundle, поэтому `planning.generate_architecture`, `cost.estimate_monthly` и `security.review_plan` могут выполняться сразу, если они выбраны.
7. В **Mode A** ещё раз вызвать `POST /mcp` с методом `tools/list`, чтобы получить выбранный набор tools
8. В **Mode A** вызвать `POST /mcp` с методом `tools/call` для конкретного tool
9. В **Mode B** пропустить второй `tools/list` и вместо этого вызвать `capsule.list_tools`, затем `capsule.call_tool`
10. `DELETE /mcp` с тем же `Mcp-Session-Id`, чтобы завершить сессию

### Примеры JSON-RPC вызовов

Initialize:

```bash
curl -i -X POST "http://127.0.0.1:62776/mcp" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {}
  }'
```

Если вызвать `capsule.list_tools` до `getMoreContext`, ответ останется `status: ok`, но явно вернёт:

- `hasActiveCapsule: false`
- `nextTool: "getMoreContext"`
- `nextArguments.context_request_id`

Это позволяет статическому MCP-клиенту продолжить flow без угадывания следующего шага.

List tools after initialization:

```bash
curl -X POST "http://127.0.0.1:62776/mcp" \
  -H "Content-Type: application/json" \
  -H "Mcp-Session-Id: <session-id>" \
  -d '{
    "jsonrpc": "2.0",
    "id": 2,
    "method": "tools/list",
    "params": {}
  }'
```

Call `getMoreContext`:

```bash
curl -X POST "http://127.0.0.1:62776/mcp" \
  -H "Content-Type: application/json" \
  -H "Mcp-Session-Id: <session-id>" \
  -d '{
    "jsonrpc": "2.0",
    "id": 3,
    "method": "tools/call",
    "params": {
      "name": "getMoreContext",
      "arguments": {
        "context_request_id": "<context-request-id>",
        "task_description": "Plan a FastAPI SaaS app on AWS under 300 USD per month."
      }
    }
  }'
```

### Smoke test MCP-клиента (`smartmcp-http`)

Этот smoke test проверяет реальный MCP client flow, а не только raw `curl`-протокол.

Рекомендуемая конфигурация на время проверки:

- выключить локальный stdio-сервер `smartmcp`;
- оставить включённым только remote `smartmcp-http`;
- после рестарта backend обязательно сделать reload MCP servers в клиенте.

Пример минимального `.kilo/kilo.json`:

```jsonc
{
  "$schema": "https://app.kilo.ai/config.json",
  "mcp": {
    "smartmcp-http": {
      "type": "remote",
      "url": "http://127.0.0.1:62776/mcp",
      "enabled": true
    }
  }
}
```

Порядок проверки:

1. Перезапустить backend, если менялись `.env.docker` или `docker-compose.yml`.
2. Reload MCP servers в клиенте.
3. Вызвать `smartmcp-http_getMoreContext` с осмысленным task description.
4. Убедиться, что ответ содержит:
   - `status: ok`
   - `policy_decision: allowed`
   - `artifactId`
   - `selectedToolNames` с `planning.generate_architecture`, `cost.estimate_monthly`, `security.review_plan`, `iac.generate_terraform`
   - `hiddenToolNames` с `aws.apply_terraform` и `aws.delete_resource`
5. Выбрать подходящий client flow:
   - **Mode A: dynamic tools** — повторно вызвать `tools/list` и затем напрямую вызывать tools из Tool Capsule.
   - **Mode B: static registry** — вызвать `capsule.list_tools`, затем выполнить нужный tool через `capsule.call_tool`.

В Mode B, если `capsule.list_tools` вызван слишком рано, используйте поля `nextTool` и `nextArguments` из ответа напрямую.

Пример payload для fallback-вызова в Mode B:

```json
{
  "name": "capsule.call_tool",
  "arguments": {
    "tool_name": "planning.generate_architecture",
    "arguments": {}
  }
}
```

Terminate session:

```bash
curl -X DELETE "http://127.0.0.1:62776/mcp" \
  -H "Mcp-Session-Id: <session-id>"
```

Frontend checks:

```bash
cd frontend
npm install
npm run typecheck
npm run test
npm run build
```

## Главные endpoints

- `POST /api/cloud-accounts/aws/connect`
- `POST /api/control-plane/plan`
- `POST /mcp`
- `DELETE /mcp`
- `GET /mcp/tools/list/{capsule_id}`
- `POST /mcp/tools/call/{capsule_id}`
- `GET /api/tool-capsules/{capsule_id}`
- `GET /api/artifacts/{artifact_id}`
- `GET /api/audit-events`
- `GET /api/billing/summary`
- `POST /api/approvals`

## Docker (production)

```bash
cp .env.docker .env

# Minimum deployment (without MongoDB)
docker compose up -d

# With MongoDB persistence
SMART_MCP_USE_MONGODB=true docker compose --profile all up -d
```

After start:
- Frontend: `http://localhost:3000`
- OpenAPI docs: `http://localhost:62776/docs`

## Docker (development)

```bash
docker compose -f docker-compose.dev.yml --profile all up -d
```

Dev ports: frontend `:3000`, backend `:62776`, mongo `:27017`.

## Ограничения текущей реализации

- Нет live AWS discovery, только безопасный scaffold под read-only connector.
- Нет `apply` path, direct cloud mutation и unattended provisioning.
- MongoDB adapter реализован (motor), in-memory используется по умолчанию.

## Документация реализации

- `docs/implementation/vertical-slice.md`
- `.kilo/plans/1779902732056-crisp-panda.md`
- `frontend/README.md`
