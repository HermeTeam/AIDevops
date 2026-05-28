import { useMemo, useState } from "react";

import { useAuditQuery } from "../../api/queries";
import { DataTable } from "../../shared/components/DataTable";
import { ErrorNotice } from "../../shared/components/ErrorNotice";
import { TokenBadge } from "../../shared/components/StatusBadge";
import { compactId, formatDateTime } from "../../shared/utils/format";
import { toneForStatus } from "../../shared/utils/severity";

export function AuditPage() {
  const { data, error } = useAuditQuery();
  const [eventFilter, setEventFilter] = useState("all");
  const [search, setSearch] = useState("");
  const events = data?.items ?? [];
  const eventTypes = Array.from(new Set(events.map((event) => event.event_type))).sort();
  const filtered = useMemo(
    () =>
      events.filter((event) => {
        const matchesType = eventFilter === "all" || event.event_type === eventFilter;
        const query = search.toLowerCase();
        const matchesSearch = !query || event.summary.toLowerCase().includes(query) || (event.capsule_id ?? "").toLowerCase().includes(query);
        return matchesType && matchesSearch;
      }),
    [eventFilter, events, search],
  );

  return (
    <div className="page-stack">
      <section className="page-hero">
        <p className="eyebrow">Activity / Audit</p>
        <h1>Readable audit stream</h1>
        <p>Trace request, routing, capsule, artifact, tool calls and governance actions.</p>
      </section>
      <ErrorNotice error={error} />
      <section className="panel">
        <div className="filter-row">
          <select aria-label="Filter audit event type" value={eventFilter} onChange={(event) => setEventFilter(event.target.value)}>
            <option value="all">All event types</option>
            {eventTypes.map((type) => <option key={type} value={type}>{type}</option>)}
          </select>
          <input aria-label="Search audit" placeholder="Search summary or capsule id" value={search} onChange={(event) => setSearch(event.target.value)} />
        </div>
        <DataTable
          items={filtered}
          empty="No audit events match the current filter."
          columns={[
            { key: "time", header: "Time", render: (event) => formatDateTime(event.created_at) },
            { key: "type", header: "Type", render: (event) => <TokenBadge value={event.event_type} tone={toneForStatus(event.event_type)} /> },
            { key: "summary", header: "Summary", render: (event) => event.summary },
            { key: "capsule", header: "Capsule", render: (event) => compactId(event.capsule_id) },
            { key: "artifact", header: "Artifact", render: (event) => compactId(event.artifact_id) },
          ]}
        />
      </section>
    </div>
  );
}
