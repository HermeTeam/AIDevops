import { Link } from "react-router-dom";

import { useAuditQuery, useBillingQuery } from "../../api/queries";
import { useRunState } from "../../app/run-state";
import { MetricCard } from "../../shared/components/MetricCard";
import { StatusBadge, TokenBadge } from "../../shared/components/StatusBadge";
import { compactId, formatUsd } from "../../shared/utils/format";
import { toneForSeverity, toneForStatus } from "../../shared/utils/severity";

export function OverviewPage() {
  const { capsule, artifact, approvals } = useRunState();
  const { data: billing } = useBillingQuery();
  const { data: audit } = useAuditQuery();
  const highRiskCount = artifact?.security_findings.filter((finding) => ["high", "critical"].includes(finding.severity.toLowerCase())).length ?? 0;

  return (
    <div className="page-stack">
      <section className="page-hero">
        <p className="eyebrow">Governance-first dashboard</p>
        <h1>One point of understanding, control and decision</h1>
        <p>Entity-centric overview for the implemented backend slice: plan-only agent workflows, Tool Capsules, cost/security evidence and audit.</p>
      </section>

      <section className="metric-grid">
        <MetricCard label="Current mode" value={capsule?.policy_mode ?? "plan_only"} detail="Direct apply and unattended provisioning are not exposed." tone="warning" />
        <MetricCard
          label="Smart MCP balance"
          value={billing ? formatUsd(billing.billing.balance) : "-"}
          detail={billing?.billing.restricted_mode ? "Restricted mode is active." : "Workspace can create plans and tool calls."}
          tone={billing?.billing.restricted_mode ? "danger" : "success"}
        />
        <MetricCard label="Visible tools" value={capsule?.selected_tool_ids.length ?? 0} detail={`${capsule?.hidden_tools.length ?? 0} hidden by policy`} tone="info" />
        <MetricCard label="Security risk" value={highRiskCount} detail="High or critical findings in the current artifact." tone={highRiskCount ? "danger" : "success"} />
      </section>

      <section className="two-column-grid">
        <article className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Latest run</p>
              <h2>{artifact?.workload_type.replaceAll("_", " ") ?? "No planning run yet"}</h2>
            </div>
            <TokenBadge value={capsule?.intent.intent ?? "not_started"} tone="info" />
          </div>
          {artifact ? (
            <>
              <p className="assistant-message">{artifact.adr_summary}</p>
              <div className="summary-grid">
                <div className="summary-tile"><span>Artifact</span><strong>{compactId(artifact.id)}</strong><Link to="/artifacts">Open</Link></div>
                <div className="summary-tile"><span>Capsule</span><strong>{compactId(capsule?.id)}</strong><Link to="/capsules">Inspect</Link></div>
                <div className="summary-tile"><span>Cost range</span><strong>{formatUsd(artifact.cost_estimate.monthly_estimate_low)}-{formatUsd(artifact.cost_estimate.monthly_estimate_high)}</strong><Link to="/billing">Billing</Link></div>
              </div>
            </>
          ) : (
            <p className="subtle-copy">Start with Agent Run to create a Tool Capsule and artifact bundle.</p>
          )}
        </article>

        <article className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Next actions</p>
              <h2>Review queue</h2>
            </div>
            <StatusBadge tone="warning">{approvals.length} approvals</StatusBadge>
          </div>
          <ul className="action-list">
            <li><Link to="/run">Generate or refresh a plan from the assistant surface.</Link></li>
            <li><Link to="/capsules">Review exposed and hidden tools with policy reasons.</Link></li>
            <li><Link to="/artifacts">Inspect Terraform, cost assumptions and security evidence.</Link></li>
            <li><Link to="/audit">Trace the request, capsule, tool call and approval chain.</Link></li>
          </ul>
        </article>
      </section>

      {artifact ? (
        <section className="panel">
          <div className="panel__header">
            <div>
              <p className="eyebrow">Security findings</p>
              <h2>Evidence-first risk summary</h2>
            </div>
          </div>
          <div className="finding-strip">
            {artifact.security_findings.map((finding) => (
              <article key={finding.id}>
                <TokenBadge value={finding.severity} tone={toneForSeverity(finding.severity)} />
                <strong>{finding.summary}</strong>
                <p>{finding.recommended_action}</p>
              </article>
            ))}
          </div>
        </section>
      ) : null}

      <section className="panel">
        <div className="panel__header">
          <div>
            <p className="eyebrow">Activity</p>
            <h2>Latest audit events</h2>
          </div>
          <Link to="/audit" className="text-link">Open audit</Link>
        </div>
        <div className="timeline-list">
          {(audit?.items ?? []).slice(-5).reverse().map((event) => (
            <div key={event.id} className="timeline-item">
              <TokenBadge value={event.event_type} tone={toneForStatus(event.reason_code ?? event.event_type)} />
              <span>{event.summary}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
