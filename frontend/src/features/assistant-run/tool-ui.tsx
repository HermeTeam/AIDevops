import { makeAssistantToolUI } from "@assistant-ui/react";

interface SmartMcpToolArgs {
  [key: string]: unknown;
}

interface SmartMcpToolResult {
  summary?: string;
  status?: string;
  evidence?: string[];
  warnings?: string[];
}

export const SmartMcpToolUI = makeAssistantToolUI<SmartMcpToolArgs, SmartMcpToolResult>({
  toolName: "smart_mcp_tool_call",
  render: ({ args, result, status }) => (
    <div className="tool-ui-card">
      <span className="eyebrow">assistant-ui tool surface</span>
      <strong>{String(args.toolName ?? "Smart MCP tool")}</strong>
      <p>Status: {"type" in status ? status.type : "unknown"}</p>
      {result?.summary ? <p>{result.summary}</p> : null}
    </div>
  ),
});
