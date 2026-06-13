# Smart MCP Frontend

Governance-first UI for the implemented Smart MCP Cloud Control Plane backend slice.

## Stack

- Vite
- React
- TypeScript strict mode
- assistant-ui dependency and tool UI integration boundary
- TanStack Query
- Tailwind CSS tokens + custom control-plane styling
- Vitest + Testing Library

## Run Locally

Start the backend from the repository root:

```bash
uvicorn smart_mcp_control_plane.main:app --reload
```

Start the frontend:

```bash
cd frontend
npm install
npm run dev
```

Default API base URL is `http://127.0.0.1:62776`.

Override it with:

```bash
VITE_SMART_MCP_API_BASE_URL=http://127.0.0.1:62776 npm run dev
```

## Checks

```bash
npm run typecheck
npm run test
npm run build
```

## Implemented Surfaces

- Overview
- Agent Run
- Catalog
- Tool Capsule detail
- Artifact detail
- Approvals
- Activity / Audit
- Billing
- Policies

## Current Limitations

- No streaming assistant runtime yet; the UI uses a controlled assistant-run adapter over `POST /api/control-plane/plan`.
- Catalog uses active run state until backend list endpoints exist.
- Live AWS discovery and persistence remain backend follow-ups.
- Approvals remain governance/review states and do not unlock direct cloud execution.
