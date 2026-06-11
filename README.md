# Smart MCP Cloud Control Plane

This repository contains the first backend vertical slice for the `Smart MCP Cloud Control Plane`, based on the BRD/PRD/TRD and the user stories development plan.

Implemented slice:

- `FastAPI` API for the `AWS-first`, `plan-only`, `review-first` scenario.
- Intent classification for user requests.
- Deterministic policy filtering and hidden dangerous tools.
- Session-specific `Tool Capsule` with TTL.
- MCP-like `tools/list` and `tools/call` endpoints.
- Generation of a plan-only artifact bundle: ADR summary, Terraform, cost estimate, security findings.
- Audit trail, approval-as-governance state, billing skeleton.

## MCP server catalog

The `allmcps/` catalog currently contains provider registries for AWS, Google Cloud, Azure, Alibaba Cloud, DigitalOcean, and Hetzner.

Current coverage:

- **158 MCP servers** total;
- **14 related components** (registry/docs/plugins/ecosystem references);
- by provider:
  - AWS — `62`
  - Google Cloud — `55`
  - Alibaba Cloud — `11`
  - Azure — `5`
  - DigitalOcean — `21`
  - Hetzner — `4`

### API / tool function coverage estimate

The exact number of functions cannot be calculated deterministically, because not all remote MCP servers publish a complete tool inventory in one place, and some servers overlap in their operations. However, based on the current catalogs, it is reasonable to estimate that they cover **at least ~1200 MCP-exposed API/tool functions**, with a realistic overall surface area of **roughly 1200–2500 operations**.

This includes:

- hundreds of operations in `Azure MCP Server` (`200+ tools` according to the upstream README);
- large multi-service catalogs for AWS, Google Cloud, and Alibaba Cloud;
- tens-of-thousands-scale OpenAPI surface in the managed `Alibaba Cloud OpenAPI MCP Server Core`;
- `147 tools` in `lazyants/hetzner-mcp-server` alone;
- dozens of DigitalOcean service endpoints with separate toolsets for each product.

## Stack

- Python 3.12+
- FastAPI
- Pydantic v2
- In-memory persistence for local development and tests
- MongoDB local container scaffold in `docker-compose.dev.yml` for future adapter work
- Frontend: Vite, React, TypeScript, assistant-ui, TanStack Query

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
uvicorn smart_mcp_control_plane.main:app --reload
```

The API will be available at `http://127.0.0.1:8000`.

OpenAPI: `http://127.0.0.1:8000/docs`

## Tests

```bash
pytest
```

### Testing via MCP Inspector CLI

The automated integration suite uses the official `modelcontextprotocol/inspector` in CLI mode and a test stdio MCP adapter: `tests/fixtures/smart_mcp_inspector_stdio_server.py`.

Covered scenarios:

- `tools/list` for a policy-filtered Tool Capsule;
- successful `tools/call` for allowed tools;
- policy error for hidden tools.

Requirements:

- Node.js with `npx`;
- the first run downloads the official `@modelcontextprotocol/inspector` package.

Run:

```bash
SMART_MCP_RUN_INSPECTOR_TESTS=1 pytest -m inspector
```

By default, these tests are skipped so regular `pytest` does not depend on Node.js or a network npm package install.

### Manual testing via MCP Inspector UI

For interactive verification of Smart-MCP, you can run the same test stdio MCP adapter in the Inspector UI.

Launch Inspector from the terminal:

```bash
npx @modelcontextprotocol/inspector python3 tests/fixtures/smart_mcp_inspector_stdio_server.py
```

After startup, open the Inspector UI in your browser.

If you configure the server manually through the Inspector form, fill the fields in **exactly** like this:

```
┌─────────────────────────────────────────────────────────┐
│  Transport Type:  [ stdio                          ▼ ]  │
│  Command:         [ python3                           ]  │
│  Arguments:       [ tests/fixtures/smart_mcp_inspector… ]  │
└─────────────────────────────────────────────────────────┘
```

| Field | Value | What NOT to specify |
|---|---|---|
| **Transport Type** | `stdio` | SSE, Streamable HTTP |
| **Command** | `python3` | `tools/list`, `tools/call`, script path |
| **Arguments** | `tests/fixtures/smart_mcp_inspector_stdio_server.py` | flags, MCP methods |

> ⚠️ **Common mistake:** if you put `tools/list` or any other MCP method into the **Command** field,
> Inspector will try to execute it as a system command and will return:
> ```
> Error in /stdio route: Error: spawn tools/list ENOENT
> ```
> This means the stdio command is configured incorrectly. The **Command** field must contain
> only the interpreter (`python`, `node`, `uvx`, etc.), not an MCP method.

In the Inspector tabs, you can verify:

- **Tools** — the set of available tools, including the absence of `aws.apply_terraform` and `aws.delete_resource`;
- **Tool call** — execution of `planning.generate_architecture`, `cost.estimate_monthly`, `security.review_plan`;
- **Policy behavior** — attempting to call a hidden tool and receiving a deterministic policy error;
- **Structured output** — presence of `status`, `summary`, `data`, and `policy_decision` in the tool call response.

Recommended manual smoke flow:

1. Launch the Inspector UI.
2. Connect `python3 tests/fixtures/smart_mcp_inspector_stdio_server.py` as a stdio server.
3. Confirm that only safe plan/read tools are visible in the tools list.
4. Call `cost.estimate_monthly` and verify the structured result.
5. Try calling `aws.apply_terraform` and verify that Inspector shows the `hidden_tool` policy error.

## Connecting SmartMCP as an MCP server in Claude Code, Codex, OpenCode, and KiloCode

The audience for this section is developers who want to connect the current SmartMCP vertical slice to a local AI coding client without writing a separate bridge.

At this stage, the repository already includes a ready-to-use **local stdio MCP adapter**:

- `tests/fixtures/smart_mcp_inspector_stdio_server.py`

This adapter:

- starts SmartMCP in-process;
- creates a test Tool Capsule for `PLAN_PROMPT`;
- exposes SmartMCP tools through the standard MCP `stdio` transport;
- additionally exposes utility tools: `mcp.list_servers`, `mcp.connect_server`, `mcp.list_connected_tools`.

> Important: the repository now includes an MCP HTTP endpoint at `POST /mcp` and `DELETE /mcp` for session termination. The stdio adapter remains the safest fallback for local development and for clients whose HTTP MCP transport expects SSE/streaming semantics that are not part of the current Phase 1 implementation.

### Common prerequisites

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
```

For the configs below, it is safer to use **absolute paths**:

- Python: `/512-2/Smart-MCP/.venv/bin/python`
- Adapter script: `/512-2/Smart-MCP/tests/fixtures/smart_mcp_inspector_stdio_server.py`

If `claude`, `codex`, `opencode`, or `kilo` is started outside the activated virtualenv, this avoids errors such as `spawn ... ENOENT` or `ModuleNotFoundError`.

### Claude Code

The simplest option is a project-scoped `.mcp.json` in the repository root:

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

Alternative via CLI:

```bash
claude mcp add --transport stdio smartmcp -- \
  /512-2/Smart-MCP/.venv/bin/python \
  /512-2/Smart-MCP/tests/fixtures/smart_mcp_inspector_stdio_server.py
```

After that, verify the server inside Claude Code via `/mcp`.

### Codex

Add the server to `~/.codex/config.toml`:

```toml
[mcp_servers.smartmcp]
command = "/512-2/Smart-MCP/.venv/bin/python"
args = ["/512-2/Smart-MCP/tests/fixtures/smart_mcp_inspector_stdio_server.py"]
```

If you need a separate Python path or environment variables, you can add them next to it:

```toml
[mcp_servers.smartmcp.env]
PYTHONPATH = "/512-2/Smart-MCP/src"
```

### OpenCode

Add the MCP server to the project `opencode.json` or the global `~/.config/opencode/opencode.json`:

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

If the project already has an `opencode.json`, it is enough to add the `mcp` section.

### KiloCode

Add the MCP server to `kilo.json`, `.kilo/kilo.json`, or the global `~/.config/kilo/kilo.json`:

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

After restarting the session, the server will appear in the MCP list; if needed, it can be enabled or disabled via `/mcps`.

### What to verify after connection

In any of the clients, it is useful to run the same smoke test:

1. Confirm that the `smartmcp` server connected successfully.
2. Verify that the tools `planning.generate_architecture`, `cost.estimate_monthly`, and `security.review_plan` are visible.
3. Call `mcp.list_servers` to see the built-in MCP server catalog.
4. Call `cost.estimate_monthly` with test arguments and verify the structured output.
5. If needed, connect an external catalog server via `mcp.connect_server`.

If the client does not see the tools, first check:

- that dependencies were installed with `pip install -e .[dev]`;
- that the correct `.venv` Python path is specified;
- that the path to `tests/fixtures/smart_mcp_inspector_stdio_server.py` is absolute;
- that the client actually started a `stdio` process rather than trying to interpret an MCP method as a shell command.

## MCP HTTP / Streamable Endpoint

SmartMCP now exposes an MCP-compatible HTTP endpoint suitable for Phase 1 streamable-style MCP integrations:

- `POST /mcp`
- `DELETE /mcp`

Current scope:

- supported: `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, `completion/complete`, `resources/list`, `prompts/list`;
- supported transport lifecycle: `Mcp-Session-Id` based sessions + `DELETE /mcp` termination;
- **NEW**: `GET /mcp` SSE streaming (supports anonymous connections and session-bound streams with periodic keepalive);
- **NEW**: `OPTIONS /mcp` for CORS preflight support.

### Start the backend

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
uvicorn smart_mcp_control_plane.main:app --reload
```

The MCP HTTP endpoint will be available at `http://127.0.0.1:8000/mcp`.

### Claude Code over HTTP

```json
{
  "mcpServers": {
    "smartmcp": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

### Codex over HTTP

```toml
[mcp_servers.smartmcp]
url = "http://127.0.0.1:8000/mcp"
```

### OpenCode

OpenCode compatibility with the current POST-only MCP HTTP transport still needs verification. Until that is confirmed, prefer the stdio configuration shown above.

### KiloCode over HTTP

```jsonc
{
  "$schema": "https://app.kilo.ai/config.json",
  "mcp": {
    "smartmcp": {
      "type": "remote",
      "url": "http://127.0.0.1:8000/mcp",
      "enabled": true
    }
  }
}
```

### MCP session flow

1. `POST /mcp` with `initialize`
2. Read `Mcp-Session-Id` from the response headers
3. `POST /mcp` with `notifications/initialized` and the same `Mcp-Session-Id`
4. `POST /mcp` with `tools/list` to receive `getMoreContext`
5. Optionally call `completion/complete` for `getMoreContext.context_request_id`
6. `POST /mcp` with `tools/call` for `getMoreContext`
7. `POST /mcp` with `tools/list` again to receive the selected tool set
8. `POST /mcp` with `tools/call` for the actual tool you want to execute
9. `DELETE /mcp` with the same `Mcp-Session-Id` to terminate the session

### Example JSON-RPC calls

Initialize:

```bash
curl -i -X POST "http://127.0.0.1:8000/mcp" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {}
  }'
```

List tools after initialization:

```bash
curl -X POST "http://127.0.0.1:8000/mcp" \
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
curl -X POST "http://127.0.0.1:8000/mcp" \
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

Terminate the session:

```bash
curl -X DELETE "http://127.0.0.1:8000/mcp" \
  -H "Mcp-Session-Id: <session-id>"
```

### End-to-End (E2E) HTTP Test Case

The following bash script demonstrates a complete, successful E2E flow for the task: *"Create index.html with hello world and deploy it on AWS EC2 with Elastic IP"*. 

> **Prerequisite:** Ensure `SMART_MCP_OPENROUTER_API_KEY` is correctly set in your `.env.docker` file, and the backend container has been restarted to load it.

```bash
MCP_URL="http://127.0.0.1:8000/mcp"

# 1. Initialize
INIT_RESPONSE=$(curl -s -D- -X POST "$MCP_URL" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}')
SESSION_ID=$(echo "$INIT_RESPONSE" | grep -i "mcp-session-id" | tr -d '\r' | awk '{print $2}')

# 2. Notify initialized
curl -s -X POST "$MCP_URL" -H "Content-Type: application/json" -H "Mcp-Session-Id: $SESSION_ID" \
  -d '{"jsonrpc":"2.0","method":"notifications/initialized","params":{}}'

# 3. List tools (returns getMoreContext)
curl -s -X POST "$MCP_URL" -H "Content-Type: application/json" -H "Mcp-Session-Id: $SESSION_ID" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'

# 4. Get context_request_id via completion
COMPLETION_RESPONSE=$(curl -s -X POST "$MCP_URL" -H "Content-Type: application/json" -H "Mcp-Session-Id: $SESSION_ID" \
  -d '{"jsonrpc":"2.0","id":3,"method":"completion/complete","params":{"ref":{"type":"ref/tool","name":"getMoreContext"},"argument":{"name":"context_request_id","value":""}}}')
CONTEXT_REQUEST_ID=$(echo "$COMPLETION_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['result']['completion']['values'][0])")

# 5. Call getMoreContext with the task description
curl -s -X POST "$MCP_URL" -H "Content-Type: application/json" -H "Mcp-Session-Id: $SESSION_ID" \
  -d "{
    \"jsonrpc\":\"2.0\",
    \"id\":4,
    \"method\":\"tools/call\",
    \"params\":{
      \"name\":\"getMoreContext\",
      \"arguments\":{
        \"context_request_id\":\"$CONTEXT_REQUEST_ID\",
        \"task_description\":\"Create a simple index.html file with hello world content and deploy it on AWS EC2 instance with an Elastic IP address. The EC2 instance should be in us-east-1 region, use t3.micro instance type, and have security group allowing HTTP (port 80) and SSH (port 22) access.\"
      }
    }
  }"

# 6. List tools again (now returns the filtered Tool Capsule: planning.generate_architecture, cost.estimate_monthly, security.review_plan, iac.generate_terraform)
curl -s -X POST "$MCP_URL" -H "Content-Type: application/json" -H "Mcp-Session-Id: $SESSION_ID" \
  -d '{"jsonrpc":"2.0","id":5,"method":"tools/list","params":{}}'

# 7. Call the generated planning tool
curl -s -X POST "$MCP_URL" -H "Content-Type: application/json" -H "Mcp-Session-Id: $SESSION_ID" \
  -d '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"planning.generate_architecture","arguments":{}}}'

# 8. Terminate the session
curl -s -X DELETE "$MCP_URL" -H "Mcp-Session-Id: $SESSION_ID"
```

**Expected Outcome:**
- Step 5 returns a structured response with `policy_decision: "allowed"`, listing the selected safe tools and hiding dangerous ones (`aws.apply_terraform`, `aws.delete_resource`) due to the `plan_only` policy.
- Step 7 successfully executes the architecture generation and logs an audit event.
- Step 8 returns `200 OK`, and any subsequent request with the same `SESSION_ID` returns `404 Not Found`.

Frontend checks:

```bash
cd frontend
npm install
npm run typecheck
npm run test
npm run build
```

## Main endpoints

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

# IMPORTANT: Ensure SMART_MCP_OPENROUTER_API_KEY is set in .env.docker for LLM features (getMoreContext) to work.

# Minimum deployment (without MongoDB)
docker compose up -d

# With MongoDB persistence
SMART_MCP_USE_MONGODB=true docker compose --profile all up -d
```

> **Note:** The `docker-compose.yml` backend service now explicitly includes `env_file: .env.docker` to ensure all required environment variables (including LLM API keys) are correctly loaded into the container.

After startup:
- Frontend: `http://localhost:3000`
- OpenAPI docs: `http://localhost:8000/docs` (exposed by nginx)

## Docker (development)

```bash
docker compose -f docker-compose.dev.yml --profile all up -d
```

Dev ports: frontend `:3000`, backend `:8000`, mongo `:27017`.

## Limitations of the current implementation

- No live AWS discovery yet, only a safe scaffold for a read-only connector.
- No `apply` path, direct cloud mutation, or unattended provisioning.
- MongoDB adapter is implemented (`motor`), but in-memory storage is used by default.

## Implementation documentation

- `docs/implementation/vertical-slice.md`
- `.kilo/plans/1779902732056-crisp-panda.md`
- `frontend/README.md`
