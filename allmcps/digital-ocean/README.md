# DigitalOcean MCP servers catalog

Собран каталог конфигураций MCP-серверов экосистемы DigitalOcean.

# Что внутри:

- 21 server entries
- 2 related components
- единый local MCP server через @digitalocean/mcp
- 19 hosted remote MCP services DigitalOcean
- 1 legacy archived MCP server для App Platform

## Что покрыто

- **Official hosted remote MCP services** DigitalOcean
- **Official local unified MCP server** через `@digitalocean/mcp`
- **Legacy archived MCP server** для App Platform
- **Связанные компоненты** вроде `llms.txt` и основной документации MCP

## Формат

Основной файл: `servers.json`

Для каждой записи сохранены:
- `id` — стабильный идентификатор
- `name` — имя сервера
- `owner` — `digitalocean`, `digitalocean-labs`, `external`
- `status` — `managed`, `ga`, `archived`, `deprecated`, `external`
- `transport` — `http`, `stdio`
- `source` — URL документации или репозитория
- `repo_path` — путь в репозитории, если есть
- `config` — каноническая или наиболее типовая конфигурация
- `notes` — ограничения, auth-требования, особенности endpoint

## Источники

- https://docs.digitalocean.com/reference/mcp/
- https://docs.digitalocean.com/reference/mcp/configure-mcp/
- https://docs.digitalocean.com/reference/mcp/use-local-mcp/
- https://docs.digitalocean.com/reference/mcp/mcp-tools/
- https://github.com/digitalocean-labs/mcp-digitalocean
- https://github.com/digitalocean/digitalocean-mcp

## Замечания

- Для **remote MCP** DigitalOcean публикует отдельный HTTP endpoint почти для каждого сервиса.
- Для **local MCP** используется единый `stdio` сервер `@digitalocean/mcp` с фильтрацией по `--services`.
- Большинство remote endpoints требуют bearer token в заголовке `Authorization`, кроме сервиса документации `docs`.
- Репозиторий `digitalocean/digitalocean-mcp` архивирован и заменён на `digitalocean-labs/mcp-digitalocean`.
