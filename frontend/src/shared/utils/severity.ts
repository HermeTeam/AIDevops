export type BadgeTone = "neutral" | "info" | "success" | "warning" | "danger";

export function toneForSeverity(value: string | null | undefined): BadgeTone {
  switch (value?.toLowerCase()) {
    case "critical":
    case "high":
      return "danger";
    case "medium":
      return "warning";
    case "low":
      return "info";
    default:
      return "neutral";
  }
}

export function toneForStatus(value: string | boolean | null | undefined): BadgeTone {
  if (typeof value === "boolean") return value ? "danger" : "success";
  switch (value?.toLowerCase()) {
    case "ok":
    case "passed":
    case "allowed":
    case "connected_read_only":
      return "success";
    case "pending_review":
    case "estimate_only":
    case "plan_only":
      return "warning";
    case "blocked":
    case "hidden":
    case "restricted":
      return "danger";
    case "read_only":
    case "review_first":
      return "info";
    default:
      return "neutral";
  }
}
