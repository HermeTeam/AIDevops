import { useCapsuleToolsQuery } from "../../api/queries";
import { useRunState } from "../../app/run-state";
import { DataTable } from "../../shared/components/DataTable";
import { EmptyState } from "../../shared/components/EmptyState";
import { StatusBadge, TokenBadge } from "../../shared/components/StatusBadge";
import { compactId, formatDateTime } from "../../shared/utils/format";
import { toneForStatus } from "../../shared/utils/severity";

export function CapsuleDetailPage() {
  const { capsule } = useRunState();
  const toolsQuery = useCapsuleToolsQuery(capsule?.id ?? null);

  if (!capsule) {
    return <EmptyState title="No Tool Capsule yet" body="Generate a plan from Agent Run to inspect selected and hidden tools." />;
  }

  const isExpired = new Date(capsule.expires_at).getTime() <= Date.now();

  return (
    <div className="page-stack">
      <section className="page-hero page-hero--split">
        <div>
          <p className="eyebrow">Tool Capsule</p>
          <h1>{compactId(capsule.id)}</h1>
          <p>Session-scoped MCP surface with deterministic policy filtering before tool exposure.</p>
        </div>
        <div className="badge-column">
          <TokenBadge value={capsule.policy_mode} tone={toneForStatus(capsule.policy_mode)} />
          <StatusBadge tone={isExpired ? "danger" : "success"}>{isExpired ? "Expired" : "Active"}</StatusBadge>
          <span className="subtle-copy">Expires {formatDateTime(capsule.expires_at)}</span>
        </div>
      </section>

      <section className="info-grid">
        <article className="panel"><p className="eyebrow">Intent</p><strong>{capsule.intent.intent}</strong><span>{capsule.intent.workload_type}</span></article>
        <article className="panel"><p className="eyebrow">Provider</p><strong>{capsule.intent.cloud_provider.toUpperCase()}</strong><span>budget {capsule.intent.budget_limit_monthly ?? "not set"}</span></article>
        <article className="panel"><p className="eyebrow">Confidence</p><strong>{Math.round(capsule.intent.confidence * 100)}%</strong><span>{capsule.intent.ambiguity_flags.length} ambiguity flags</span></article>
        <article className="panel"><p className="eyebrow">Fingerprint</p><strong>{compactId(capsule.context_fingerprint)}</strong><span>Version {capsule.version}</span></article>
      </section>

      <section className="panel">
        <div className="panel__header"><div><p className="eyebrow">Visible tools</p><h2>Exposed MCP surface</h2></div><StatusBadge tone="success">{toolsQuery.data?.tools.length ?? 0} callable</StatusBadge></div>
        <DataTable
          items={toolsQuery.data?.tools ?? []}
          empty="No callable tools loaded yet."
          columns={[
            { key: "name", header: "Tool", render: (tool) => tool.name },
            { key: "provider", header: "Provider", render: (tool) => tool.provider },
            { key: "category", header: "Category", render: (tool) => <TokenBadge value={tool.category} tone="info" /> },
            { key: "description", header: "Description", render: (tool) => tool.description },
          ]}
        />
      </section>

      <section className="panel panel--danger-edge">
        <div className="panel__header"><div><p className="eyebrow">Hidden by policy</p><h2>Dangerous tools are not callable</h2></div><StatusBadge tone="danger">{capsule.hidden_tools.length} hidden</StatusBadge></div>
        <DataTable
          items={capsule.hidden_tools}
          columns={[
            { key: "name", header: "Tool", render: (tool) => tool.name },
            { key: "reason", header: "Reason code", render: (tool) => <TokenBadge value={tool.reason_code} tone="danger" /> },
            { key: "human", header: "Explanation", render: (tool) => tool.human_reason },
          ]}
        />
      </section>

      <section className="panel">
        <div className="panel__header"><div><p className="eyebrow">Risk boundaries</p><h2>Non-negotiable controls</h2></div></div>
        <div className="badge-row">{capsule.risk_boundaries.map((boundary) => <TokenBadge key={boundary} value={boundary} tone="warning" />)}</div>
      </section>
    </div>
  );
}
