import { useEffect, useId, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";

import { smartMcpApi, SmartMcpApiError } from "../../api/client";
import { useCapsuleToolsQuery, useConnectAwsAccountMutation, useThreadDetailQuery } from "../../api/queries";
import { parseSseStream, type StreamEventPayload } from "../../api/sse";
import type { ApprovalRequest, ConversationThread, ToolDefinition } from "../../api/types";
import { queryKeys } from "../../api/queries";
import { useRunState } from "../../app/run-state";
import { DataTable } from "../../shared/components/DataTable";
import { ErrorNotice } from "../../shared/components/ErrorNotice";
import { StatusBadge, TokenBadge } from "../../shared/components/StatusBadge";
import { compactId, formatUsd } from "../../shared/utils/format";
import { toneForStatus } from "../../shared/utils/severity";
import { ThreadList } from "./ThreadList";

const promptExamples = [
  "Deploy FastAPI + Postgres + Redis + S3 uploads on AWS under $300/month",
  "Plan a public media upload service on AWS under $250/month",
  "Plan an AI backend on AWS under $500/month",
];

export function AssistantRunPage() {
  const sessionId = useId().replaceAll(":", "");
  const queryClient = useQueryClient();
  const [prompt, setPrompt] = useState(promptExamples[0]);
  const [accountName, setAccountName] = useState("sandbox-account");
  const [streamText, setStreamText] = useState("");
  const [streamEvents, setStreamEvents] = useState<StreamEventPayload[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [streamError, setStreamError] = useState<Error | null>(null);
  const {
    cloudAccount,
    setCloudAccount,
    capsule,
    artifact,
    currentThread,
    setCurrentThread,
    threadMessages,
    setThreadMessages,
    setRunResult,
    addToolCall,
    addApproval,
    toolCalls,
  } = useRunState();

  const connectMutation = useConnectAwsAccountMutation();
  const threadDetail = useThreadDetailQuery(currentThread?.id ?? null);
  const toolsQuery = useCapsuleToolsQuery(capsule?.id ?? null);
  const visibleTools = toolsQuery.data?.tools ?? [];
  const safeActionTools = useMemo(() => visibleTools.filter((tool) => !tool.name.includes("apply") && !tool.name.includes("delete")), [visibleTools]);

  useEffect(() => {
    if (threadDetail.data) {
      setCurrentThread(threadDetail.data.thread);
      setThreadMessages(threadDetail.data.messages);
    }
  }, [threadDetail.data, setCurrentThread, setThreadMessages]);

  async function connectAccount() {
    const response = await connectMutation.mutateAsync({ account_name: accountName, external_id: "ui-demo" });
    setCloudAccount(response.cloud_account);
  }

  async function startStreamingRun() {
    setStreaming(true);
    setStreamError(null);
    setStreamText("");
    setStreamEvents([]);

    const response = await smartMcpApi.streamChat({
      prompt,
      session_id: sessionId,
      thread_id: currentThread?.id ?? null,
    });

    parseSseStream(
      response,
      (event) => {
        setStreamEvents((current) => [...current, event]);
        if (event.type === "text_delta" && event.data) {
          setStreamText((current) => current + event.data);
        }
        if (event.type === "capsule_ref" && event.capsule_id) {
          void smartMcpApi.getCapsule(event.capsule_id).then((payload) => {
            if (artifact) setRunResult(payload.capsule, artifact);
          });
        }
        if (event.type === "artifact_ref" && event.artifact_id) {
          void smartMcpApi.getArtifact(event.artifact_id).then((payload) => {
            if (capsule) setRunResult(capsule, payload.artifact);
          });
        }
        if (event.type === "tool_result" && event.tool_name && event.tool_output) {
          addToolCall(event.tool_name, event.tool_output as any);
          if (event.tool_name === "governance.create_approval" && event.tool_output.data && typeof (event.tool_output.data as any).id === "string") {
            addApproval((event.tool_output.data as unknown) as ApprovalRequest);
          }
        }
      },
      (error) => {
        setStreaming(false);
        setStreamError(error);
      },
      async (doneEvent) => {
        setStreaming(false);
        const threadId = doneEvent.thread_id ?? currentThread?.id ?? null;
        const capsuleId = doneEvent.capsule_id ?? null;
        const artifactId = doneEvent.artifact_id ?? null;

        if (capsuleId && artifactId) {
          const [capsulePayload, artifactPayload] = await Promise.all([
            smartMcpApi.getCapsule(capsuleId),
            smartMcpApi.getArtifact(artifactId),
          ]);
          setRunResult(capsulePayload.capsule, artifactPayload.artifact);
        }

        if (threadId) {
          await queryClient.invalidateQueries({ queryKey: queryKeys.threads });
          const detail = await smartMcpApi.getThread(threadId);
          setCurrentThread(detail.thread);
          setThreadMessages(detail.messages);
        }
      },
    );
  }

  async function callTool(tool: ToolDefinition) {
    if (!capsule) return;
    const response = await smartMcpApi.callTool(capsule.id, {
      tool_name: tool.name,
      arguments: tool.name === "governance.create_approval" && artifact ? { artifactId: artifact.id, policyReason: "manual_review_requested" } : {},
    });
    addToolCall(tool.name, response.result);
    await queryClient.invalidateQueries({ queryKey: queryKeys.audit });
  }

  function resumeThread(thread: ConversationThread) {
    setCurrentThread(thread);
    setStreamText("");
    setStreamEvents([]);
  }

  const currentError = connectMutation.error ?? streamError;

  return (
    <div className="page-stack">
      <section className="page-hero page-hero--split">
        <div>
          <p className="eyebrow">Streaming chat</p>
          <h1>Conversation persistence and resume</h1>
          <p>
            Streaming-first agent workflow with persistent threads, recent runs, resumable history and policy-aware plan execution.
          </p>
        </div>
        <div className="assistant-runtime-card">
          <span className="eyebrow">assistant-ui boundary</span>
          <strong>Thread + stream mapping</strong>
          <p>Frontend consumes SSE events and maps them into message, tool and artifact state while keeping the UI ready for richer assistant-ui runtime parts.</p>
        </div>
      </section>

      <ErrorNotice error={currentError} />

      <section className="two-column-grid">
        <ThreadList currentThreadId={currentThread?.id ?? null} onResume={resumeThread} />

        <article className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Workspace setup</p>
              <h2>Connect AWS account</h2>
            </div>
            <TokenBadge value={cloudAccount?.status ?? "not_configured"} tone={toneForStatus(cloudAccount?.status)} />
          </div>
          <label className="field-label" htmlFor="account-name">Account name</label>
          <div className="inline-form">
            <input id="account-name" value={accountName} onChange={(event) => setAccountName(event.target.value)} />
            <button className="button button--secondary" onClick={connectAccount} disabled={connectMutation.isPending}>
              {connectMutation.isPending ? "Connecting..." : "Connect read-only"}
            </button>
          </div>
          <p className="subtle-copy">Live AWS discovery remains a backend follow-up, but conversation persistence is fully active.</p>
        </article>
      </section>

      <section className="panel panel--accent">
        <div className="panel__header">
          <div>
            <p className="eyebrow">Prompt</p>
            <h2>{currentThread ? `Resume: ${currentThread.title}` : "Start new streaming run"}</h2>
          </div>
          <div className="badge-row">
            <StatusBadge tone="warning">SSE</StatusBadge>
            {currentThread ? <TokenBadge value={compactId(currentThread.id)} tone="info" /> : null}
          </div>
        </div>
        <div className="prompt-examples">
          {promptExamples.map((example) => (
            <button key={example} className="chip-button" onClick={() => setPrompt(example)}>
              {example}
            </button>
          ))}
        </div>
        <label className="field-label" htmlFor="planning-prompt">Planning prompt</label>
        <textarea id="planning-prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)} rows={5} />
        <button className="button" onClick={() => void startStreamingRun()} disabled={streaming}>
          {streaming ? "Streaming..." : currentThread ? "Continue thread" : "Start streaming plan"}
        </button>
      </section>

      <section className="two-column-grid">
        <article className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Thread history</p>
              <h2>Persisted messages</h2>
            </div>
            <StatusBadge tone="info">{threadMessages.length} message(s)</StatusBadge>
          </div>
          <div className="message-list">
            {threadMessages.length ? (
              threadMessages.map((message) => (
                <article key={message.id} className={message.role === "user" ? "message-card message-card--user" : "message-card"}>
                  <div className="message-card__header">
                    <strong>{message.role}</strong>
                    <span className="subtle-copy">{compactId(message.id)}</span>
                  </div>
                  {message.content_parts.map((part, index) => (
                    <div key={`${message.id}-${index}`} className="message-part">
                      <TokenBadge value={part.type} tone="info" />
                      <p>{part.text ?? part.tool_summary ?? part.tool_name ?? compactId(part.capsule_id ?? part.artifact_id ?? "")}</p>
                    </div>
                  ))}
                </article>
              ))
            ) : (
              <p className="subtle-copy">No stored messages yet.</p>
            )}
            {streamText ? (
              <article className="message-card">
                <div className="message-card__header">
                  <strong>assistant (streaming)</strong>
                  <StatusBadge tone={streaming ? "warning" : "success"}>{streaming ? "live" : "done"}</StatusBadge>
                </div>
                <p className="assistant-message">{streamText}</p>
              </article>
            ) : null}
          </div>
        </article>

        <article className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Stream events</p>
              <h2>Runtime trace</h2>
            </div>
            <StatusBadge tone={streaming ? "warning" : "success"}>{streaming ? "streaming" : "idle"}</StatusBadge>
          </div>
          <DataTable
            items={streamEvents}
            empty="No stream events yet."
            columns={[
              { key: "type", header: "Type", render: (event) => <TokenBadge value={event.type} tone={toneForStatus(event.type)} /> },
              { key: "tool", header: "Tool", render: (event) => event.tool_name ?? "-" },
              { key: "data", header: "Data", render: (event) => event.data ?? compactId(event.capsule_id ?? event.artifact_id ?? null) },
            ]}
          />
        </article>
      </section>

      {capsule && artifact ? (
        <section className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Current plan result</p>
              <h2>{artifact.workload_type.replaceAll("_", " ")}</h2>
            </div>
            <div className="badge-row">
              <TokenBadge value={capsule.intent.intent} tone="info" />
              <TokenBadge value={capsule.policy_mode} tone={toneForStatus(capsule.policy_mode)} />
            </div>
          </div>
          <div className="summary-grid">
            <div className="summary-tile">
              <span>Capsule</span>
              <strong>{compactId(capsule.id)}</strong>
              <Link to="/capsules">Inspect policy</Link>
            </div>
            <div className="summary-tile">
              <span>Cost estimate</span>
              <strong>{formatUsd(artifact.cost_estimate.monthly_estimate_low)}-{formatUsd(artifact.cost_estimate.monthly_estimate_high)}</strong>
              <Link to="/artifacts">Open evidence</Link>
            </div>
            <div className="summary-tile">
              <span>Security findings</span>
              <strong>{artifact.security_findings.length}</strong>
              <Link to="/artifacts">Review findings</Link>
            </div>
            <div className="summary-tile">
              <span>Hidden tools</span>
              <strong>{capsule.hidden_tools.length}</strong>
              <Link to="/policies">Why hidden?</Link>
            </div>
          </div>
          <p className="assistant-message">{artifact.adr_summary}</p>
        </section>
      ) : null}

      {capsule ? (
        <section className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Callable tools</p>
              <h2>Active capsule actions</h2>
            </div>
            <StatusBadge tone="success">{safeActionTools.length} exposed</StatusBadge>
          </div>
          <div className="tool-action-grid">
            {safeActionTools.map((tool) => (
              <button key={tool.name} className="tool-action" onClick={() => void callTool(tool)}>
                <span>{tool.provider} / {tool.category}</span>
                <strong>{tool.name}</strong>
                <small>{tool.description}</small>
              </button>
            ))}
          </div>
        </section>
      ) : null}

      {toolCalls.length ? (
        <section className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Tool evidence</p>
              <h2>Structured outputs</h2>
            </div>
          </div>
          <DataTable
            items={toolCalls}
            columns={[
              { key: "tool", header: "Tool", render: (item) => item.toolName },
              { key: "status", header: "Status", render: (item) => <TokenBadge value={item.result.status} tone={toneForStatus(item.result.status)} /> },
              { key: "summary", header: "Summary", render: (item) => item.result.summary },
              { key: "audit", header: "Audit", render: (item) => compactId(item.result.audit_event_id) },
            ]}
          />
        </section>
      ) : null}

      {currentError instanceof SmartMcpApiError && currentError.reasonCode === "hidden_tool" ? (
        <div className="notice notice--warning">Hidden dangerous tools are policy-visible on the Capsule and Policies pages, but never exposed as callable actions.</div>
      ) : null}
    </div>
  );
}
