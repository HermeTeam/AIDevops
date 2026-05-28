import { SmartMcpApiError } from "../../api/client";

export function ErrorNotice({ error }: { error: unknown }) {
  if (!error) return null;
  if (error instanceof SmartMcpApiError) {
    return (
      <div className="notice notice--danger" role="alert">
        <strong>{error.reasonCode}</strong>
        <span>{error.message}</span>
      </div>
    );
  }
  return (
    <div className="notice notice--danger" role="alert">
      <strong>Unexpected error</strong>
      <span>{error instanceof Error ? error.message : "Unknown failure"}</span>
    </div>
  );
}
