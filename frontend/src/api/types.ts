export type PolicyMode = "read_only" | "plan_only" | "review_first";
export type PolicyDecision = "allowed" | "hidden" | "blocked" | "approval_required";

export interface CloudAccount {
  id: string;
  created_at: string;
  workspace_id: string;
  provider: string;
  account_name: string;
  onboarding_mode: string;
  status: string;
  external_id: string | null;
}

export interface IntentClassificationResult {
  intent: string;
  cloud_provider: string;
  workload_type: string;
  risk_mode: PolicyMode;
  budget_limit_monthly: number | null;
  confidence: number;
  ambiguity_flags: string[];
  clarification_questions: string[];
  extracted_keywords: string[];
}

export interface HiddenTool {
  tool_id: string;
  name: string;
  reason_code: string;
  human_reason: string;
}

export interface ToolCapsule {
  id: string;
  created_at: string;
  version: number;
  organization_id: string;
  workspace_id: string;
  user_id: string;
  agent_id: string;
  session_id: string;
  context_fingerprint: string;
  selected_tool_ids: string[];
  hidden_tools: HiddenTool[];
  policy_mode: PolicyMode;
  risk_boundaries: string[];
  intent: IntentClassificationResult;
  expires_at: string;
  replacement_of: string | null;
  update_reason: string;
}

export interface CostEstimate {
  currency: string;
  monthly_estimate_low: number;
  monthly_estimate_high: number;
  assumptions: string[];
  high_cost_components: string[];
  budget_limit_monthly: number | null;
  within_budget: boolean | null;
  label: string;
}

export interface SecurityFinding {
  id: string;
  severity: string;
  category: string;
  summary: string;
  evidence: string;
  recommended_action: string;
  affected_entity: string;
}

export interface ArtifactBundle {
  id: string;
  created_at: string;
  capsule_id: string;
  workspace_id: string;
  workload_type: string;
  adr_summary: string;
  terraform_hcl: string;
  validation_result: {
    status: string;
    engine: string;
    checks: string[];
  };
  cost_estimate: CostEstimate;
  security_findings: SecurityFinding[];
  diagram_spec: Record<string, unknown> | null;
}

export interface ToolDefinition {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
  outputSchema: Record<string, unknown>;
  provider: string;
  category: string;
}

export interface ToolOutput {
  status: string;
  summary: string;
  data: Record<string, unknown>;
  evidence: string[];
  warnings: string[];
  policy_decision: PolicyDecision;
  audit_event_id: string;
}

export interface AuditEvent {
  id: string;
  created_at: string;
  event_type: string;
  organization_id: string;
  workspace_id: string;
  user_id: string;
  agent_id: string;
  capsule_id: string | null;
  artifact_id: string | null;
  summary: string;
  reason_code: string | null;
  data: Record<string, unknown>;
}

export interface BillingSummary {
  workspace_id: string;
  current_plan: string;
  balance: number;
  restricted_mode: boolean;
  low_balance_threshold: number;
}

export interface ApprovalRequest {
  id: string;
  created_at: string;
  workspace_id: string;
  requester_user_id: string;
  agent_id: string;
  capsule_id: string;
  artifact_id: string | null;
  policy_reason: string;
  status: string;
  cost_impact_summary: string | null;
  security_summary: string | null;
}

export interface ApiErrorDetail {
  reasonCode: string;
  message: string;
}

export interface MessageContentPart {
  type: string;
  text?: string | null;
  tool_name?: string | null;
  tool_args?: Record<string, unknown> | null;
  tool_status?: string | null;
  tool_summary?: string | null;
  capsule_id?: string | null;
  artifact_id?: string | null;
  audit_event_id?: string | null;
}

export interface ConversationMessage {
  id: string;
  thread_id: string;
  role: string;
  content_parts: MessageContentPart[];
  created_at: string;
}

export interface ConversationThread {
  id: string;
  workspace_id: string;
  organization_id: string;
  user_id: string;
  agent_id: string;
  title: string;
  status: string;
  capsule_ids: string[];
  artifact_ids: string[];
  archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface ThreadDetail {
  thread: ConversationThread;
  messages: ConversationMessage[];
}
