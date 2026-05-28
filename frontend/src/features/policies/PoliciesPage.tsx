import { Link } from "react-router-dom";

import { useRunState } from "../../app/run-state";
import { DataTable } from "../../shared/components/DataTable";
import { EmptyState } from "../../shared/components/EmptyState";
import { StatusBadge, TokenBadge } from "../../shared/components/StatusBadge";

const blockedClasses = ["direct apply", "delete resource", "mutating cloud operation", "unattended provisioning"];

export function PoliciesPage() {
  const { capsule } = useRunState();
  return (
    <div className="page-stack">
      <section className="page-hero">
        <p className="eyebrow">Policy visibility</p>
        <h1>Governance logic must be visible</h1>
        <p>Current MVP exposes policy mode, blocked action classes and hidden tools from the active Tool Capsule.</p>
      </section>
      <section className="two-column-grid">
        <article className="panel">
          <div className="panel__header"><div><p className="eyebrow">Active mode</p><h2>{capsule?.policy_mode ?? "plan_only"}</h2></div><StatusBadge tone="warning">No direct apply</StatusBadge></div>
          <div className="badge-row">{blockedClasses.map((item) => <TokenBadge key={item} value={item} tone="danger" />)}</div>
        </article>
        <article className="panel">
          <p className="eyebrow">Policy copy</p>
          <h2>Review-first semantics</h2>
          <p className="assistant-message">Approvals are review/governance states for PR or workflow gates. They do not unlock direct cloud execution in this release.</p>
        </article>
      </section>
      <section className="panel panel--danger-edge">
        <div className="panel__header"><div><p className="eyebrow">Hidden tools</p><h2>Blocked before exposure</h2></div><Link to="/capsules" className="text-link">Open capsule</Link></div>
        {capsule ? (
          <DataTable
            items={capsule.hidden_tools}
            columns={[
              { key: "name", header: "Tool", render: (tool) => tool.name },
              { key: "reason", header: "Reason", render: (tool) => <TokenBadge value={tool.reason_code} tone="danger" /> },
              { key: "explanation", header: "Explanation", render: (tool) => tool.human_reason },
            ]}
          />
        ) : (
          <EmptyState title="No active capsule" body="Create a planning run to see hidden tools and policy reasons." />
        )}
      </section>
    </div>
  );
}
