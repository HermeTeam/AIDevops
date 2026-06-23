from __future__ import annotations

from dataclasses import dataclass, field

from smart_mcp_control_plane.domain.models import (
    Agent,
    AgentConfirmationPolicy,
    ApprovalRequest,
    ArtifactBundle,
    AuditEvent,
    CloudAccount,
    ClientIntegration,
    LLMInteraction,
    McpServer,
    Organization,
    SessionProfile,
    Tool,
    ToolCapsule,
    ToolConfirmationRequest,
    ToolContextRequest,
    User,
    Workspace,
)


@dataclass
class InMemoryStore:
    organizations: dict[str, Organization] = field(default_factory=dict)
    workspaces: dict[str, Workspace] = field(default_factory=dict)
    users: dict[str, User] = field(default_factory=dict)
    agents: dict[str, Agent] = field(default_factory=dict)
    client_integrations: dict[str, ClientIntegration] = field(default_factory=dict)
    cloud_accounts: dict[str, CloudAccount] = field(default_factory=dict)
    tool_registry: dict[str, Tool] = field(default_factory=dict)
    mcp_servers: dict[str, McpServer] = field(default_factory=dict)
    capsules: dict[str, ToolCapsule] = field(default_factory=dict)
    artifacts: dict[str, ArtifactBundle] = field(default_factory=dict)
    audit_events: dict[str, AuditEvent] = field(default_factory=dict)
    approvals: dict[str, ApprovalRequest] = field(default_factory=dict)
    session_profiles: dict[str, SessionProfile] = field(default_factory=dict)
    tool_context_requests: dict[str, ToolContextRequest] = field(default_factory=dict)
    llm_interactions: dict[str, LLMInteraction] = field(default_factory=dict)
    tool_confirmations: dict[str, ToolConfirmationRequest] = field(default_factory=dict)
    agent_confirmation_policies: dict[str, AgentConfirmationPolicy] = field(default_factory=dict)
