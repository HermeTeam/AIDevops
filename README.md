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

The API will be available at `http://127.0.0.1:62776`.

OpenAPI: `http://127.0.0.1:62776/docs`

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

- `GET /mcp`
- `POST /mcp`
- `OPTIONS /mcp`
- `DELETE /mcp`

Current scope:

- supported: `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, `completion/complete`, `resources/list`, `prompts/list`;
- supported transport lifecycle: `Mcp-Session-Id` based sessions + `DELETE /mcp` termination;
- `GET /mcp` SSE streaming (supports anonymous connections and session-bound streams with periodic keepalive);
- `OPTIONS /mcp` for CORS preflight support;
- best-effort stale-session recovery for remote MCP clients that retry `tools/call -> getMoreContext` after a backend restart.

### Transport notes

- `GET /mcp` may be opened before `initialize`; anonymous SSE connections are accepted for compatibility with MCP HTTP clients that establish the stream first.
- If a remote MCP client reuses an old `Mcp-Session-Id` after the backend has restarted, SmartMCP can recover the session on a direct `getMoreContext` tool call and create a fresh context request automatically.
- Regular post-delete semantics are unchanged: once a session is explicitly terminated with `DELETE /mcp`, follow-up requests with the same session ID still return `404 Not Found`.

### Start the backend

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
uvicorn smart_mcp_control_plane.main:app --reload
```

The MCP HTTP endpoint will be available at `http://127.0.0.1:62776/mcp`.

### Claude Code over HTTP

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

### Codex over HTTP

```toml
[mcp_servers.smartmcp]
url = "http://127.0.0.1:62776/mcp"
```

### OpenCode

OpenCode can use the current MCP HTTP transport now that SmartMCP supports `GET /mcp` SSE streaming and `OPTIONS /mcp`. If a specific OpenCode version still shows transport issues, fall back to the stdio configuration shown above and verify that the remote server is the only enabled SmartMCP entry during testing.

### KiloCode over HTTP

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

SmartMCP now supports two client modes:

- **Mode A: dynamic MCP tool lists** — the client re-runs `tools/list` after `getMoreContext` and invokes the newly exposed capsule tools directly.
- **Mode B: static client registry fallback** — the client keeps a static registry and continues via `capsule.list_tools` and `capsule.call_tool`.

Canonical bridge tool names are `capsule.list_tools` and `capsule.call_tool`.
For compatibility with older client wrappers, SmartMCP also accepts the aliases `capsulelist_tools` and `capsulecall_tool` on incoming `tools/call` requests.

1. Optionally open `GET /mcp` first to establish the SSE stream.
2. `POST /mcp` with `initialize`
3. Read `Mcp-Session-Id` from the response headers
4. `POST /mcp` with `notifications/initialized` and the same `Mcp-Session-Id`
5. `POST /mcp` with `tools/list` to receive the session-control tools: `getMoreContext`, `capsule.list_tools`, `capsule.call_tool`
6. Optionally call `completion/complete` for `getMoreContext.context_request_id`
7. `POST /mcp` with `tools/call` for `getMoreContext`
   - this creates both a Tool Capsule and its plan-only artifact bundle, so `planning.generate_architecture`, `cost.estimate_monthly`, and `security.review_plan` can execute immediately if selected.
8. In **Mode A**, `POST /mcp` with `tools/list` again to receive the selected capsule tool set
9. In **Mode A**, `POST /mcp` with `tools/call` for the actual tool you want to execute
10. In **Mode B**, skip the second `tools/list` and instead call `capsule.list_tools`, then `capsule.call_tool`
11. `DELETE /mcp` with the same `Mcp-Session-Id` to terminate the session

If the backend was restarted and a remote MCP client retries `getMoreContext` using an old session ID, SmartMCP performs best-effort recovery for that session and creates a fresh context request automatically.

### Example JSON-RPC calls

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

If `capsule.list_tools` is called before `getMoreContext`, the response stays `status: ok` but explicitly reports:

- `hasActiveCapsule: false`
- `nextTool: "getMoreContext"`
- `nextArguments.context_request_id`

This allows a static-registry client to continue without guessing the next step.

Terminate the session:

```bash
curl -X DELETE "http://127.0.0.1:62776/mcp" \
  -H "Mcp-Session-Id: <session-id>"
```

### End-to-End (E2E) HTTP Test Case

The following bash script demonstrates a complete, successful E2E flow for the task: *"Create index.html with hello world and deploy it on AWS EC2 with Elastic IP"*. 

> **Prerequisite:** Ensure `SMART_MCP_OPENROUTER_API_KEY` is correctly set in your `.env.docker` file, and the backend container has been restarted to load it.

```bash
MCP_URL="http://127.0.0.1:62776/mcp"

# 1. Initialize
INIT_RESPONSE=$(curl -s -D- -X POST "$MCP_URL" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}')
SESSION_ID=$(echo "$INIT_RESPONSE" | grep -i "mcp-session-id" | tr -d '\r' | awk '{print $2}')

# 2. Notify initialized
curl -s -X POST "$MCP_URL" -H "Content-Type: application/json" -H "Mcp-Session-Id: $SESSION_ID" \
  -d '{"jsonrpc":"2.0","method":"notifications/initialized","params":{}}'

# 3. List tools (returns getMoreContext plus the capsule bridge tools)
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

# 6. List tools again in Mode A (now returns the filtered Tool Capsule: planning.generate_architecture, cost.estimate_monthly, security.review_plan, iac.generate_terraform)
curl -s -X POST "$MCP_URL" -H "Content-Type: application/json" -H "Mcp-Session-Id: $SESSION_ID" \
  -d '{"jsonrpc":"2.0","id":5,"method":"tools/list","params":{}}'

# 7. Call the generated planning tool
curl -s -X POST "$MCP_URL" -H "Content-Type: application/json" -H "Mcp-Session-Id: $SESSION_ID" \
  -d '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"planning.generate_architecture","arguments":{}}}'

# 8. Terminate the session
curl -s -X DELETE "$MCP_URL" -H "Mcp-Session-Id: $SESSION_ID"
```

**Expected Outcome:**
- Step 3 returns the session-control tools `getMoreContext`, `capsule.list_tools`, and `capsule.call_tool`.
- Step 5 returns a structured response with `policy_decision: "allowed"`, an `artifactId`, the selected safe tools, and the hidden dangerous ones (`aws.apply_terraform`, `aws.delete_resource`) due to the `plan_only` policy.
- Step 7 successfully executes the architecture generation from the generated artifact bundle and logs an audit event.
- Step 8 returns `200 OK`, and any subsequent request with the same `SESSION_ID` returns `404 Not Found`.

### MCP client smoke test (KiloCode / `smartmcp-http`)

This smoke test verifies the remote MCP server through the MCP client itself rather than with raw `curl`.

**Recommended Kilo config during the test:**
- disable the local stdio `smartmcp` server;
- leave only the remote `smartmcp-http` server enabled;
- reload MCP servers after backend restarts.

Example `.kilo/kilo.json` fragment:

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

Smoke procedure:

1. Restart the backend if you changed `.env.docker` or `docker-compose.yml`.
2. Reload MCPs in the client.
3. Call `smartmcp-http_getMoreContext` with a task such as:
   - `Create a simple index.html file with hello world content and deploy it on AWS EC2 instance with an Elastic IP address. The EC2 instance should be in us-east-1 region, use t3.micro instance type, and have a security group allowing HTTP (port 80) and SSH (port 22) access.`
4. Verify that the tool response contains:
   - `status: ok`
   - `policy_decision: allowed`
   - `artifactId`
   - `selectedToolNames` including `planning.generate_architecture`, `cost.estimate_monthly`, `security.review_plan`, `iac.generate_terraform`
   - `hiddenToolNames` including `aws.apply_terraform` and `aws.delete_resource`
5. Choose the client flow that matches your MCP client:
   - **Mode A: dynamic tool lists** — call `tools/list` again and invoke the returned capsule tools directly.
   - **Mode B: static client registry** — call `capsule.list_tools`, inspect the returned tool names, then invoke the desired tool through `capsule.call_tool`.

In Mode B, if you accidentally call `capsule.list_tools` too early, use the returned `nextTool` and `nextArguments` fields directly.

Example fallback payload for Mode B:

```json
{
  "name": "capsule.call_tool",
  "arguments": {
    "tool_name": "planning.generate_architecture",
    "arguments": {}
  }
}
```

Observed result in this repository after the transport fixes:
- `smartmcp-http_getMoreContext` succeeds as a real MCP tool call;
- Tool Capsule creation works after backend restarts;
- stale session reuse is recovered on `getMoreContext` instead of failing with `Session not found`.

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
- `GET /mcp`
- `POST /mcp`
- `OPTIONS /mcp`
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
- OpenAPI docs: `http://localhost:62776/docs`

## Docker (development)

```bash
docker compose -f docker-compose.dev.yml --profile all up -d
```

Dev ports: frontend `:3000`, backend `:62776`, mongo `:27017`.

## Limitations of the current implementation

- No live AWS discovery yet, only a safe scaffold for a read-only connector.
- No `apply` path, direct cloud mutation, or unattended provisioning.
- MongoDB adapter is implemented (`motor`), but in-memory storage is used by default.

## Implementation documentation

- `docs/implementation/vertical-slice.md`
- `.kilo/plans/1779902732056-crisp-panda.md`
- `frontend/README.md`
