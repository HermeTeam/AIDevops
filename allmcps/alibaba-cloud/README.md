# Alibaba Cloud MCP servers catalog

Собран каталог конфигураций MCP-серверов экосистемы Alibaba Cloud.

# Что внутри:

- 11 server entries
- 3 related components
- официальный managed remote OpenAPI MCP Server
- официальный MCP Proxy
product-specific official MCP servers для:
- - DMS
- - DataWorks
- - DevOps / Yunxiao
- - Cloud Ops
- - ACK
- - RDS OpenAPI
- - AnalyticDB PostgreSQL
- - Observability
- - ESA
- - PolarDB-X


## Что покрыто

- **Official Alibaba Cloud managed remote MCP** для OpenAPI surface
- **Official product-specific local MCP servers** от `aliyun`
- **Related components** вроде MCP Proxy и официального списка local MCP servers
- Сервера для cloud operations, databases, analytics, DevOps, containers, observability и edge scenarios

## Формат

Основной файл: `servers.json`

Для каждой записи сохранены:
- `id` — стабильный идентификатор
- `name` — имя сервера
- `owner` — `aliyun`, `alibabacloud`, `external`
- `status` — `managed`, `ga`, `preview`, `official`
- `transport` — `remote-via-proxy`, `stdio`, `stdio-or-http`, `stdio-or-sse`, `stdio-or-http-or-sse`
- `source` — URL документации или репозитория
- `repo_path` — путь в репозитории, если есть
- `config` — каноническая или наиболее типовая конфигурация
- `notes` — ограничения, auth-требования, особенности запуска

## Источники

- https://github.com/aliyun/alibabacloud-api-mcp-server
- https://github.com/aliyun/alibabacloud-dms-mcp-server
- https://github.com/aliyun/alibabacloud-dataworks-mcp-server
- https://github.com/aliyun/alibabacloud-devops-mcp-server
- https://github.com/aliyun/alibaba-cloud-ops-mcp-server
- https://github.com/aliyun/alibabacloud-ack-mcp-server
- https://github.com/aliyun/alibabacloud-rds-openapi-mcp-server
- https://github.com/aliyun/alibabacloud-adbpg-mcp-server
- https://github.com/aliyun/alibabacloud-observability-mcp-server
- https://github.com/aliyun/mcp-server-esa
- https://github.com/aliyun/alibabacloud-polardbx-mcp-server
- https://www.alibabacloud.com/help/en/openapi/user-guide/openapi-mcp-server-guide

## Замечания

- Для **Alibaba Cloud OpenAPI MCP Server** рекомендуемый путь — официальный managed remote server, часто через `alibabacloud.mcp-proxy`.
- Внутри Alibaba Cloud экосистемы уже есть крупный набор **official product MCP servers**, а не только один универсальный сервер.
- Часть серверов поддерживает только `stdio`, часть — `stdio + HTTP/SSE`, а часть ориентирована на remote hosted mode.
- Для большинства локальных серверов используются `AK/SK`, STS token или product-specific access tokens.
