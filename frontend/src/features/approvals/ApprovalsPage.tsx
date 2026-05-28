import { Link } from "react-router-dom";

import { useRunState } from "../../app/run-state";
import { DataTable } from "../../shared/components/DataTable";
import { EmptyState } from "../../shared/components/EmptyState";
import { TokenBadge } from "../../shared/components/StatusBadge";
import { compactId, formatDateTime } from "../../shared/utils/format";
import { toneForStatus } from "../../shared/utils/severity";

export function ApprovalsPage() {
  const { approvals } = useRunState();
  return (
    <div className="page-stack">
      <section className="page-hero">
        <p className="eyebrow">Approvals</p>
        <h1>Review gates, not cloud execution permissions</h1>
        <p>In this MVP, approvals are governance states for review/PR workflows. They never grant direct apply capability.</p>
      </section>
      <section className="panel">
        {approvals.length ? (
          <DataTable
            items={approvals}
            columns={[
              { key: "status", header: "Status", render: (approval) => <TokenBadge value={approval.status} tone={toneForStatus(approval.status)} /> },
              { key: "reason", header: "Policy reason", render: (approval) => approval.policy_reason },
              { key: "cost", header: "Cost impact", render: (approval) => approval.cost_impact_summary ?? "-" },
              { key: "security", header: "Security summary", render: (approval) => approval.security_summary ?? "-" },
              { key: "created", header: "Created", render: (approval) => formatDateTime(approval.created_at) },
              { key: "capsule", header: "Capsule", render: (approval) => compactId(approval.capsule_id) },
            ]}
          />
        ) : (
          <EmptyState title="No approvals yet" body="Create a review approval from the Artifact page or the governance tool action." action={<Link to="/artifacts">Open artifact</Link>} />
        )}
      </section>
    </div>
  );
}
