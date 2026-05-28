import { Navigate, Route, Routes } from "react-router-dom";

import { AssistantRunPage } from "../features/assistant-run/AssistantRunPage";
import { ArtifactDetailPage } from "../features/artifacts/ArtifactDetailPage";
import { AuditPage } from "../features/audit/AuditPage";
import { BillingPage } from "../features/billing/BillingPage";
import { CapsuleDetailPage } from "../features/capsules/CapsuleDetailPage";
import { CatalogPage } from "../features/catalog/CatalogPage";
import { ApprovalsPage } from "../features/approvals/ApprovalsPage";
import { OverviewPage } from "../features/overview/OverviewPage";
import { PoliciesPage } from "../features/policies/PoliciesPage";

export function AppRouter() {
  return (
    <Routes>
      <Route path="/" element={<OverviewPage />} />
      <Route path="/run" element={<AssistantRunPage />} />
      <Route path="/catalog" element={<CatalogPage />} />
      <Route path="/capsules" element={<CapsuleDetailPage />} />
      <Route path="/artifacts" element={<ArtifactDetailPage />} />
      <Route path="/approvals" element={<ApprovalsPage />} />
      <Route path="/audit" element={<AuditPage />} />
      <Route path="/billing" element={<BillingPage />} />
      <Route path="/policies" element={<PoliciesPage />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
