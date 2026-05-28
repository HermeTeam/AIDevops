import { useCreateApprovalMutation } from "../../api/queries";
import { useRunState } from "../../app/run-state";
import { DataTable } from "../../shared/components/DataTable";
import { EmptyState } from "../../shared/components/EmptyState";
import { ErrorNotice } from "../../shared/components/ErrorNotice";
import { StatusBadge, TokenBadge } from "../../shared/components/StatusBadge";
import { formatUsd } from "../../shared/utils/format";
import { toneForSeverity, toneForStatus } from "../../shared/utils/severity";

export function ArtifactDetailPage() {
  const { artifact, capsule, addApproval } = useRunState();
  const approvalMutation = useCreateApprovalMutation();

  if (!artifact || !capsule) {
    return <EmptyState title="No artifact yet" body="Run a planning prompt to generate ADR, Terraform, cost and security evidence." />;
  }

  const currentArtifact = artifact;
  const currentCapsule = capsule;

  async function createApproval() {
    const response = await approvalMutation.mutateAsync({
      capsule_id: currentCapsule.id,
      artifact_id: currentArtifact.id,
      policy_reason: "manual_review_requested",
    });
    addApproval(response.approval);
  }

  return (
    <div className="page-stack">
      <section className="page-hero page-hero--split">
        <div>
          <p className="eyebrow">Artifact bundle</p>
          <h1>{currentArtifact.workload_type.replaceAll("_", " ")}</h1>
          <p>{currentArtifact.adr_summary}</p>
        </div>
        <div className="badge-column">
          <TokenBadge value={currentArtifact.cost_estimate.label} tone="warning" />
          <TokenBadge value={currentArtifact.validation_result.status} tone={toneForStatus(currentArtifact.validation_result.status)} />
          <StatusBadge tone="danger">No apply path</StatusBadge>
        </div>
      </section>

      <ErrorNotice error={approvalMutation.error} />

      <section className="two-column-grid">
        <article className="panel">
          <p className="eyebrow">Cost estimate</p>
          <h2>{formatUsd(currentArtifact.cost_estimate.monthly_estimate_low)}-{formatUsd(currentArtifact.cost_estimate.monthly_estimate_high)} / month</h2>
          <div className="badge-row">
            <TokenBadge value={currentArtifact.cost_estimate.within_budget === false ? "over_budget" : "budget_ok_or_unset"} tone={currentArtifact.cost_estimate.within_budget === false ? "danger" : "success"} />
            <TokenBadge value={currentArtifact.cost_estimate.currency} tone="info" />
          </div>
          <h3>Assumptions</h3>
          <ul className="action-list">{currentArtifact.cost_estimate.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
        </article>
        <article className="panel">
          <p className="eyebrow">Validation</p>
          <h2>{currentArtifact.validation_result.engine}</h2>
          <ul className="action-list">{currentArtifact.validation_result.checks.map((check) => <li key={check}>{check}</li>)}</ul>
          <button className="button" onClick={() => void createApproval()} disabled={approvalMutation.isPending}>
            {approvalMutation.isPending ? "Creating..." : "Create review approval"}
          </button>
        </article>
      </section>

      <section className="panel">
        <div className="panel__header"><div><p className="eyebrow">Terraform / OpenTofu</p><h2>Plan-only generated artifact</h2></div><StatusBadge tone="warning">copy before PR</StatusBadge></div>
        <pre className="code-block"><code>{currentArtifact.terraform_hcl}</code></pre>
      </section>

      <section className="panel">
        <div className="panel__header"><div><p className="eyebrow">Security</p><h2>Findings with evidence and action</h2></div></div>
        <DataTable
          items={currentArtifact.security_findings}
          columns={[
            { key: "severity", header: "Severity", render: (finding) => <TokenBadge value={finding.severity} tone={toneForSeverity(finding.severity)} /> },
            { key: "category", header: "Category", render: (finding) => finding.category },
            { key: "summary", header: "Summary", render: (finding) => finding.summary },
            { key: "evidence", header: "Evidence", render: (finding) => finding.evidence },
            { key: "action", header: "Action", render: (finding) => finding.recommended_action },
          ]}
        />
      </section>
    </div>
  );
}
