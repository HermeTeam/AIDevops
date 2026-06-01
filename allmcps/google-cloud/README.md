# Google Cloud MCP servers catalog

Собран каталог конфигураций MCP-серверов экосистемы Google Cloud.
## Что внутри:

- 55 entries
- managed remote MCP servers из официальной Google Cloud документации
- official open-source MCP servers от googleapis, GoogleCloudPlatform, google, googleanalytics
унифицированный паттерн конфигурации для Google Cloud remote MCP
- типовые локальные конфиги для gcloud-mcp, cloud-run-mcp, gke-mcp, mcp-security, analytics-mcp, mcp-toolbox

## Что покрыто

- **Google-managed remote MCP servers** из официальной документации Google Cloud MCP
- **Official open-source MCP servers** от `googleapis`, `GoogleCloudPlatform`, `google`, `googleanalytics`
- **Связанные компоненты** вроде индекс-репозитория `google/mcp`

## Формат

Основной файл: `servers.json`

Для каждой записи сохранены:
- `id` — стабильный идентификатор
- `name` — имя сервера
- `owner` — `google-cloud`, `googleapis`, `googlecloudplatform`, `google`, `googleanalytics`, `external`
- `status` — `managed`, `preview`, `ga`, `experimental`, `deprecated`, `external`
- `transport` — `http`, `stdio`, `http-or-stdio`, `remote-via-package`
- `source` — URL документации или репозитория
- `repo_path` — путь в репозитории, если есть
- `config` — каноническая или наиболее типовая конфигурация
- `notes` — ограничения, auth-требования, отличия по transport

## Источники

- https://github.com/google/mcp
- https://docs.cloud.google.com/mcp/supported-products
- https://docs.cloud.google.com/mcp/configure-mcp-ai-application
- https://github.com/googleapis/gcloud-mcp
- https://github.com/GoogleCloudPlatform/cloud-run-mcp
- https://github.com/GoogleCloudPlatform/gke-mcp
- https://github.com/GoogleCloudPlatform/gemini-cloud-assist-mcp
- https://github.com/google/mcp-security
- https://github.com/googleanalytics/google-analytics-mcp
- https://github.com/googleapis/genai-toolbox

## Замечания

- Для **managed remote MCP servers** в каталог записан унифицированный HTTP-конфиг с endpoint и типовым способом auth через Google credentials.
- Для части Google Cloud remote серверов реальные OAuth scopes зависят от конкретного продукта; это отмечено в `notes`.
- Для `Gemini Enterprise Agent Platform` сервер представлен как семейство toolset-endpoints, а не как сотни отдельных региональных URL.
- Для open-source серверов сохранены типовые конфиги из upstream README, даже если есть несколько вариантов запуска.
