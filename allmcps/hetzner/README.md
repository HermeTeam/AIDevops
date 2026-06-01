# Hetzner MCP servers catalog

Собран каталог конфигураций MCP-серверов экосистемы Hetzner.

## Что покрыто

# Что внутри:

- 4 server entries
- 2 related components
- community MCP servers на:
- - Python
- - Go
- - Node.js
- официальный related context:
awesome-hcloud
- docs по генерации Hetzner API token


- **Community MCP servers** для Hetzner Cloud API
- **Official related Hetzner components** вроде `awesome-hcloud` и документации по API token
- Варианты на Python, Go и Node.js

## Важное замечание

На момент исследования **официальный MCP server от Hetzner не найден**. В каталоге собраны наиболее заметные и публично документированные **community-maintained** решения вокруг Hetzner Cloud API.

## Формат

Основной файл: `servers.json`

Для каждой записи сохранены:
- `id` — стабильный идентификатор
- `name` — имя сервера
- `owner` — GitHub owner проекта
- `status` — `community`, `external`, `archived`
- `transport` — `stdio`, `stdio-or-sse`
- `source` — URL документации или репозитория
- `repo_path` — путь в репозитории, если есть
- `config` — каноническая или наиболее типовая конфигурация
- `notes` — ограничения, auth-требования, особенности запуска

## Источники

- https://github.com/dkruyt/mcp-hetzner
- https://github.com/MahdadGhasemian/mcp-hetzner-go
- https://github.com/Xodus-CO/hcloud-mcp
- https://github.com/lazyants/hetzner-mcp-server
- https://github.com/hetznercloud/awesome-hcloud
- https://docs.hetzner.com/cloud/api/getting-started/generating-api-token

## Замечания

- Все найденные MCP servers для Hetzner используют **Hetzner Cloud API token**.
- Для большинства серверов токен передаётся через `HCLOUD_TOKEN` или `HETZNER_API_TOKEN`.
- В экосистеме есть как **монолитные MCP servers**, так и **разделённые entry points** для ограничения количества tools.
- Некоторые community-серверы поддерживают только `stdio`, а некоторые — `stdio` и `SSE`.
