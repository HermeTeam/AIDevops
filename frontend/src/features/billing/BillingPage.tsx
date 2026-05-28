import { useBillingQuery } from "../../api/queries";
import { ErrorNotice } from "../../shared/components/ErrorNotice";
import { MetricCard } from "../../shared/components/MetricCard";
import { StatusBadge, TokenBadge } from "../../shared/components/StatusBadge";
import { formatUsd } from "../../shared/utils/format";

export function BillingPage() {
  const { data, error } = useBillingQuery();
  const billing = data?.billing;

  return (
    <div className="page-stack">
      <section className="page-hero">
        <p className="eyebrow">Billing & Usage</p>
        <h1>Smart MCP balance is separate from AWS cost estimates</h1>
        <p>This page explains product entitlement and restricted mode. Cloud provider cost estimates remain on Artifact pages.</p>
      </section>
      <ErrorNotice error={error} />
      <section className="metric-grid">
        <MetricCard label="Current plan" value={billing?.current_plan ?? "-"} detail="Seeded beta foundation entitlement." tone="info" />
        <MetricCard label="Balance" value={billing ? formatUsd(billing.balance) : "-"} detail="Used by backend entitlement guard." tone={billing?.restricted_mode ? "danger" : "success"} />
        <MetricCard label="Low balance threshold" value={billing ? formatUsd(billing.low_balance_threshold) : "-"} detail="Below this, UI should warn users." tone="warning" />
        <MetricCard label="Restricted mode" value={billing?.restricted_mode ? "Active" : "Inactive"} detail="Blocks planning and paid tool calls when active." tone={billing?.restricted_mode ? "danger" : "success"} />
      </section>
      <section className="panel">
        <div className="panel__header"><div><p className="eyebrow">Behavior</p><h2>Restricted-mode explanation</h2></div><TokenBadge value={billing?.restricted_mode ? "restricted" : "clear"} tone={billing?.restricted_mode ? "danger" : "success"} /></div>
        <p className="assistant-message">When restricted mode is active, the backend returns deterministic `insufficient_balance` errors for planning and tool calls. This is product billing state, not an AWS invoice or forecast.</p>
        <StatusBadge tone="info">AWS cost estimate lives on Artifact Detail</StatusBadge>
      </section>
    </div>
  );
}
