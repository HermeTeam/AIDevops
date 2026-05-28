import { StatusBadge } from "./StatusBadge";
import type { BadgeTone } from "../utils/severity";

export function MetricCard({ label, value, detail, tone = "neutral" }: { label: string; value: React.ReactNode; detail?: string; tone?: BadgeTone }) {
  return (
    <article className="metric-card">
      <div className="metric-card__topline">
        <span>{label}</span>
        <StatusBadge tone={tone}>live</StatusBadge>
      </div>
      <strong>{value}</strong>
      {detail ? <p>{detail}</p> : null}
    </article>
  );
}
