# Azure MCP servers catalog

Собран каталог конфигураций MCP-серверов экосистемы Azure.

# Что внутри:

5 server entries
3 related components
официальный Azure MCP Server
Azure DevOps MCP в двух вариантах:
hosted remote preview
local stdio
Foundry MCP в двух вариантах:
managed remote preview
legacy local deprecated
отдельно вынесены:
Azure API Center / MCP Registry
Azure Skills Plugin
archived Azure/azure-mcp

## Что покрыто

- **Official Microsoft / Azure MCP servers**
- **Azure-managed remote MCP endpoints**, где они есть
- **Official open-source Azure MCP projects** от `microsoft`, `azure-ai-foundry`
- **Связанные компоненты** вроде Azure API Center registry и Azure Skills plugin

## Формат

Основной файл: `servers.json`

Для каждой записи сохранены:
- `id` — стабильный идентификатор
- `name` — имя сервера
- `owner` — `microsoft`, `azure`, `azure-devops`, `azure-ai-foundry`, `external`
- `status` — `managed`, `preview`, `ga`, `experimental`, `deprecated`, `archived`, `external`
- `transport` — `http`, `stdio`, `streamable-http`, `stdio-or-selfhosted-http`
- `source` — URL документации или репозитория
- `repo_path` — путь в репозитории, если есть
- `config` — каноническая или наиболее типовая конфигурация
- `notes` — ограничения, auth-требования, отличия по transport

## Источники

- https://github.com/microsoft/mcp
- https://learn.microsoft.com/azure/developer/azure-mcp-server/
- https://github.com/microsoft/azure-devops-mcp
- https://learn.microsoft.com/azure/devops/mcp-server/remote-mcp-server
- https://github.com/microsoft/azure-skills
- https://github.com/Azure/MCP
- https://github.com/azure-ai-foundry/mcp-foundry
- https://learn.microsoft.com/azure/foundry/mcp/get-started

## Замечания

- Для **Azure MCP Server** сохранён основной локальный `stdio` конфиг и отмечены альтернативы `dnx`, `uvx`, `docker` и self-hosted remote deployment.
- Для **Azure DevOps MCP** каталог разделяет **hosted remote preview server** и **local stdio server**.
- Для **Foundry MCP** каталог разделяет новый **managed remote preview endpoint** и старую **deprecated local experimental implementation**.
- **Azure Skills Plugin** и **Azure API Center registry** сохранены как `related_components`, а не как самостоятельные MCP servers.
