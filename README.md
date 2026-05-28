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
