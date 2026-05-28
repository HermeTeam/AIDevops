import type { BadgeTone } from "../utils/severity";
import { humanizeToken } from "../utils/format";

export function StatusBadge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: BadgeTone }) {
  return <span className={`status-badge status-badge--${tone}`}>{children}</span>;
}

export function TokenBadge({ value, tone = "neutral" }: { value: string; tone?: BadgeTone }) {
  return <StatusBadge tone={tone}>{humanizeToken(value)}</StatusBadge>;
}
