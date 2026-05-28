import { useBillingQuery, useHealthQuery } from "../../api/queries";
import { useRunState } from "../../app/run-state";
import { TokenBadge } from "./StatusBadge";
import { toneForStatus } from "../utils/severity";

export function ScopeBar() {
  const { data: health } = useHealthQuery();
  const { data: billing } = useBillingQuery();
  const { capsule, cloudAccount } = useRunState();

  return (
    <header className="scope-bar">
      <div className="scope-bar__group">
        <span className="scope-chip">Workspace: Founding Workspace</span>
        <span className="scope-chip">Cloud: {cloudAccount?.provider.toUpperCase() ?? "AWS"}</span>
        <span className="scope-chip">Environment: Plan-only MVP</span>
        <TokenBadge value={capsule?.policy_mode ?? "plan_only"} tone={toneForStatus(capsule?.policy_mode ?? "plan_only")} />
      </div>
      <div className="scope-bar__group scope-bar__group--right">
        <input aria-label="Global search" className="global-search" placeholder="Search capsule, artifact, policy..." />
        <TokenBadge value={billing?.billing.restricted_mode ? "restricted" : "balance_ok"} tone={billing?.billing.restricted_mode ? "danger" : "success"} />
        <TokenBadge value={health?.status ?? "checking"} tone={health?.status === "ok" ? "success" : "warning"} />
      </div>
    </header>
  );
}
