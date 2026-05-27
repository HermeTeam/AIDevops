from __future__ import annotations

from dataclasses import dataclass, field

from smart_mcp_control_plane.domain.models import (
    Agent,
    ApprovalRequest,
    ArtifactBundle,
    AuditEvent,
    CloudAccount,
    ClientIntegration,
    Organization,
    Tool,
    ToolCapsule,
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
    capsules: dict[str, ToolCapsule] = field(default_factory=dict)
    artifacts: dict[str, ArtifactBundle] = field(default_factory=dict)
    audit_events: dict[str, AuditEvent] = field(default_factory=dict)
    approvals: dict[str, ApprovalRequest] = field(default_factory=dict)
