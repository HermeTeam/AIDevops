import { useId, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { SmartMcpApiError } from "../../api/client";
import {
  useCapsuleToolsQuery,
  useConnectAwsAccountMutation,
  useCreatePlanMutation,
  useToolCallMutation,
} from "../../api/queries";
import type { ApprovalRequest, ToolDefinition } from "../../api/types";
import { useRunState } from "../../app/run-state";
import { DataTable } from "../../shared/components/DataTable";
import { ErrorNotice } from "../../shared/components/ErrorNotice";
import { StatusBadge, TokenBadge } from "../../shared/components/StatusBadge";
import { compactId, formatUsd } from "../../shared/utils/format";
import { toneForStatus } from "../../shared/utils/severity";

const promptExamples = [
  "Deploy FastAPI + Postgres + Redis + S3 uploads on AWS under $300/month",
  "Plan a public media upload service on AWS under $250/month",
  "Plan an AI backend on AWS under $500/month",
];

export function AssistantRunPage() {
  const sessionId = useId().replaceAll(":", "");
  const [prompt, setPrompt] = useState(promptExamples[0]);
  const [accountName, setAccountName] = useState("sandbox-account");
  const { cloudAccount, setCloudAccount, capsule, artifact, setRunResult, addToolCall, addApproval, toolCalls } = useRunState();

  const connectMutation = useConnectAwsAccountMutation();
  const planMutation = useCreatePlanMutation();
  const toolsQuery = useCapsuleToolsQuery(capsule?.id ?? null);
  const toolCallMutation = useToolCallMutation(capsule?.id ?? null);

  const visibleTools = toolsQuery.data?.tools ?? [];
  const safeActionTools = useMemo(() => visibleTools.filter((tool) => !tool.name.includes("apply") && !tool.name.includes("delete")), [visibleTools]);

  async function connectAccount() {
    const response = await connectMutation.mutateAsync({ account_name: accountName, external_id: "ui-demo" });
    setCloudAccount(response.cloud_account);
  }

  async function createPlan() {
    const response = await planMutation.mutateAsync({ prompt, session_id: sessionId });
    setRunResult(response.capsule, response.artifact);
  }

  async function callTool(tool: ToolDefinition) {
    const response = await toolCallMutation.mutateAsync({
      tool_name: tool.name,
      arguments: tool.name === "governance.create_approval" && artifact ? { artifactId: artifact.id, policyReason: "manual_review_requested" } : {},
    });
    addToolCall(tool.name, response.result);
    if (tool.name === "governance.create_approval" && typeof response.result.data.id === "string") {
      addApproval(response.result.data as unknown as ApprovalRequest);
    }
  }

  const currentError = connectMutation.error ?? planMutation.error ?? toolCallMutation.error;

  return (
    <div className="page-stack">
      <section className="page-hero page-hero--split">
        <div>
          <p className="eyebrow">Agent workflow</p>
          <h1>Assistant Run</h1>
          <p>
            Prompt-driven control surface for plan-only AWS workflows. Built as an assistant-ui compatible thread experience with explicit governance
            evidence.
          </p>
        </div>
        <div className="assistant-runtime-card">
          <span className="eyebrow">assistant-ui</span>
          <strong>Thread surface ready</strong>
          <p>Backend currently exposes a planning API, so this MVP uses a controlled adapter boundary before streaming runtime is added.</p>
        </div>
      </section>

      <ErrorNotice error={currentError} />

      <section className="two-column-grid">
        <article className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Step 1</p>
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
          <p className="subtle-copy">This creates a read-only onboarding shell. Live AWS discovery remains a backend follow-up.</p>
        </article>

        <article className="panel panel--accent">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Step 2</p>
              <h2>Create plan</h2>
            </div>
            <StatusBadge tone="warning">No direct apply</StatusBadge>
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
          <button className="button" onClick={createPlan} disabled={planMutation.isPending}>
            {planMutation.isPending ? "Planning..." : "Generate Tool Capsule + Artifact"}
          </button>
        </article>
      </section>

      {capsule && artifact ? (
        <section className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Assistant response</p>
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
              <p className="eyebrow">Step 3</p>
              <h2>Callable capsule tools</h2>
            </div>
            <StatusBadge tone="success">{safeActionTools.length} exposed</StatusBadge>
          </div>
          <div className="tool-action-grid">
            {safeActionTools.map((tool) => (
              <button key={tool.name} className="tool-action" onClick={() => void callTool(tool)} disabled={toolCallMutation.isPending}>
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
