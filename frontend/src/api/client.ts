import type {
  ApprovalRequest,
  ArtifactBundle,
  AuditEvent,
  BillingSummary,
  CloudAccount,
  ConversationThread,
  ThreadDetail,
  ToolCapsule,
  ToolDefinition,
  ToolOutput,
} from "./types";

const API_BASE_URL = import.meta.env.VITE_SMART_MCP_API_BASE_URL ?? "http://127.0.0.1:62776";

export class SmartMcpApiError extends Error {
  constructor(
    public readonly reasonCode: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  });

  const payload = (await response.json().catch(() => null)) as unknown;
  if (!response.ok) {
    const detail = isApiErrorPayload(payload) ? payload.detail : null;
    throw new SmartMcpApiError(
      detail?.reasonCode ?? "http_error",
      detail?.message ?? `Request failed with status ${response.status}`,
      response.status,
    );
  }

  return payload as T;
}

function isApiErrorPayload(value: unknown): value is { detail: { reasonCode: string; message: string } } {
  if (typeof value !== "object" || value === null || !("detail" in value)) return false;
  const detail = (value as { detail: unknown }).detail;
  return typeof detail === "object" && detail !== null && "reasonCode" in detail && "message" in detail;
}

export const smartMcpApi = {
  health: () => request<{ status: string; service: string }>("/health"),

  connectAwsAccount: (payload: { account_name: string; external_id?: string | null }) =>
    request<{ cloud_account: CloudAccount }>("/api/cloud-accounts/aws/connect", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createPlan: (payload: { prompt: string; session_id: string }) =>
    request<{ capsule: ToolCapsule; artifact: ArtifactBundle }>("/api/control-plane/plan", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listCapsuleTools: (capsuleId: string) => request<{ tools: ToolDefinition[] }>(`/mcp/tools/list/${capsuleId}`),

  callTool: (capsuleId: string, payload: { tool_name: string; arguments?: Record<string, unknown> }) =>
    request<{ result: ToolOutput }>(`/mcp/tools/call/${capsuleId}`, {
      method: "POST",
      body: JSON.stringify({ arguments: {}, ...payload }),
    }),

  getCapsule: (capsuleId: string) => request<{ capsule: ToolCapsule }>(`/api/tool-capsules/${capsuleId}`),

  getArtifact: (artifactId: string) => request<{ artifact: ArtifactBundle }>(`/api/artifacts/${artifactId}`),

  listAuditEvents: () => request<{ items: AuditEvent[] }>("/api/audit-events"),

  getBillingSummary: () => request<{ billing: BillingSummary }>("/api/billing/summary"),

  createApproval: (payload: { capsule_id: string; artifact_id?: string | null; policy_reason: string }) =>
    request<{ approval: ApprovalRequest }>("/api/approvals", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  streamChat: (payload: { prompt: string; session_id: string; thread_id?: string | null }) =>
    fetch(`${API_BASE_URL}/api/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  listThreads: () => request<{ threads: ConversationThread[] }>("/api/threads"),

  createThread: (payload: { title: string }) =>
    request<{ thread: ConversationThread }>("/api/threads", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getThread: (threadId: string) => request<ThreadDetail>(`/api/threads/${threadId}`),

  updateThread: (threadId: string, payload: { title?: string }) =>
    request<{ thread: ConversationThread }>(`/api/threads/${threadId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteThread: (threadId: string) =>
    request<{ status: string; thread_id: string }>(`/api/threads/${threadId}`, {
      method: "DELETE",
    }),
};
