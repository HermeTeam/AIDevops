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

API будет доступен на `http://127.0.0.1:8000`.

OpenAPI: `http://127.0.0.1:8000/docs`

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
npx @modelcontextprotocol/inspector python3 tests/fixtures/smart_mcp_inspector_stdio_server.py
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
- OpenAPI docs: `http://localhost:8000/docs` (exposed by nginx)

## Docker (development)

```bash
docker compose -f docker-compose.dev.yml --profile all up -d
```

Dev ports: frontend `:3000`, backend `:8000`, mongo `:27017`.

## Ограничения текущей реализации

- Нет live AWS discovery, только безопасный scaffold под read-only connector.
- Нет `apply` path, direct cloud mutation и unattended provisioning.
- MongoDB adapter реализован (motor), in-memory используется по умолчанию.

## Документация реализации

- `docs/implementation/vertical-slice.md`
- `.kilo/plans/1779902732056-crisp-panda.md`
- `frontend/README.md`
