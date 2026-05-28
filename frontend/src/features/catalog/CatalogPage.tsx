import { Link } from "react-router-dom";

import { useRunState } from "../../app/run-state";
import { DataTable } from "../../shared/components/DataTable";
import { EmptyState } from "../../shared/components/EmptyState";
import { TokenBadge } from "../../shared/components/StatusBadge";
import { compactId } from "../../shared/utils/format";
import { toneForStatus } from "../../shared/utils/severity";

type CatalogEntity = { kind: string; id: string; name: string; status: string; link: string };

export function CatalogPage() {
  const { cloudAccount, capsule, artifact } = useRunState();
  const entities: CatalogEntity[] = [
    cloudAccount && { kind: "Cloud Account", id: cloudAccount.id, name: cloudAccount.account_name, status: cloudAccount.status, link: "/catalog" },
    capsule && { kind: "Tool Capsule", id: capsule.id, name: capsule.session_id, status: capsule.policy_mode, link: "/capsules" },
    artifact && { kind: "IaC Artifact", id: artifact.id, name: artifact.workload_type, status: artifact.validation_result.status, link: "/artifacts" },
    { kind: "Agent", id: "seeded-agent", name: "Claude Code", status: "mcp_client", link: "/run" },
  ].filter(Boolean) as CatalogEntity[];

  return (
    <div className="page-stack">
      <section className="page-hero">
        <p className="eyebrow">Catalog</p>
        <h1>Entity-centric inventory</h1>
        <p>Current MVP catalog is built from the active run state and backend audit trail until list endpoints are added.</p>
      </section>
      <section className="panel">
        {entities.length ? (
          <DataTable
            items={entities}
            columns={[
              { key: "kind", header: "Kind", render: (entity) => entity.kind },
              { key: "name", header: "Name", render: (entity) => entity.name },
              { key: "status", header: "Status", render: (entity) => <TokenBadge value={entity.status} tone={toneForStatus(entity.status)} /> },
              { key: "id", header: "ID", render: (entity) => compactId(entity.id) },
              { key: "action", header: "Action", render: (entity) => <Link to={entity.link}>Open</Link> },
            ]}
          />
        ) : (
          <EmptyState title="No active catalog entities" body="Run the assistant planning flow to create a cloud account, capsule and artifact." />
        )}
      </section>
    </div>
  );
}
