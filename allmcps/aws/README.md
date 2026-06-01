# AWS MCP servers catalog

Собран каталог конфигураций MCP-серверов экосистемы Amazon AWS.

## Что внутри:

- 62 server entries
- AWS-managed, AWS Labs и AWS-adjacent конфигурации
- canonical MCP configs (stdio, http, remote-via-proxy)
- source URLs, repo paths, notes по preview/deprecated/quirks
- отдельно добавлены related_components для:
Agent Toolkit for AWS / aws-core plugin
mcp-proxy-for-aws

## Что покрыто

- **AWS-managed / official**:
  - AWS MCP Server
  - AWS Knowledge MCP Server
  - Agent Toolkit for AWS / aws-core plugin
- **AWS Labs / awslabs/mcp**: опубликованные MCP-серверы из основного каталога `src/`
- **Специальные remote-серверы**: SageMaker Unified Studio Spark Troubleshooting / Spark Upgrade

## Формат

Основной файл: `servers.json`

Для каждой записи сохранены:
- `id` — стабильный идентификатор
- `name` — имя сервера
- `owner` — `aws`, `awslabs` или `external`
- `status` — `managed`, `preview`, `ga`, `deprecated`, `external`
- `transport` — `stdio`, `http`, `remote-via-proxy`
- `source` — исходный URL документации/репозитория
- `repo_path` — путь в репозитории, если есть
- `config` — каноническая конфигурация для MCP-клиента
- `notes` — важные ограничения и замечания

## Источники

- https://github.com/aws/agent-toolkit-for-aws
- https://github.com/aws/mcp-proxy-for-aws
- https://github.com/awslabs/mcp
- Отдельные README для серверов AWS Network и SageMaker Unified Studio

## Замечания

- Для большинства AWS Labs серверов каноническая конфигурация — локальный `stdio` сервер через `uvx`.
- Для AWS-managed серверов часто используется `mcp-proxy-for-aws`.
- Если в upstream README был показан только один вариант конфигурации, в каталог записан именно он.
- Если upstream README содержал явные аномалии в install-links или package naming, это отражено в `notes`.
