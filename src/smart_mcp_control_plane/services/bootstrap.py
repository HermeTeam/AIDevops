from __future__ import annotations

from dataclasses import dataclass
import logging

from smart_mcp_control_plane.config import settings
from smart_mcp_control_plane.domain.models import (
    Agent,
    BillingSummary,
    Organization,
    PolicyMode,
    Tool,
    ToolMutability,
    ToolRiskLevel,
    User,
    Workspace,
)
from smart_mcp_control_plane.services.artifact_generator import ArtifactGenerator
from smart_mcp_control_plane.services.control_plane import ControlPlaneService
from smart_mcp_control_plane.services.conversation_repo import ConversationRepo, InMemoryConversationRepo
from smart_mcp_control_plane.services.cost_spike_analyzer import CostSpikeAnalyzer, InMemoryCostDataProvider
from smart_mcp_control_plane.services.intent_classifier import IntentClassifier
from smart_mcp_control_plane.services.llm_client import LLMClient, StaticLLMClient
from smart_mcp_control_plane.services.mongo_conversation_repo import MongoConversationRepo
from smart_mcp_control_plane.services.openrouter_llm_client import OpenRouterLLMClient
from smart_mcp_control_plane.services.policy import PolicyEngine
from smart_mcp_control_plane.services.provider_catalog_service import ProviderCatalogService
from smart_mcp_control_plane.services.router import SmartToolRouter
from smart_mcp_control_plane.services.store import InMemoryStore
from smart_mcp_control_plane.services.streaming import StreamingChatService
from smart_mcp_control_plane.services.tool_context_orchestrator import ToolContextOrchestrator
from smart_mcp_control_plane.services.catalog_loader import get_catalog_root, load_catalog
from smart_mcp_control_plane.services.server_manager import ServerManager

logger = logging.getLogger(__name__)


@dataclass
class AppState:
    service: ControlPlaneService
    streaming: StreamingChatService
    conversation_repo: ConversationRepo
    billing: BillingSummary
    tool_context_orchestrator: ToolContextOrchestrator
    llm_client: LLMClient
    cost_spike_analyzer: CostSpikeAnalyzer
    mongo_repo: MongoConversationRepo | None = None


def _seed_tools() -> list[Tool]:
    return [
        Tool(
            id="planning.generate_architecture",
            name="planning.generate_architecture",
            description="Generate a provider-aware architecture recommendation for the active workload.",
            provider="internal",
            category="planning",
            risk_level=ToolRiskLevel.l1,
            required_permissions=[],
            mutability=ToolMutability.plan,
            supported_modes=[PolicyMode.plan_only, PolicyMode.review_first],
            tags=["architecture_planning", "saas_web_app", "ai_backend", "media_upload_app"],
        ),
        Tool(
            id="aws.read_inventory",
            name="aws.read_inventory",
            description="Summarize connected AWS account inventory in read-only mode.",
            provider="aws",
            category="discovery",
            risk_level=ToolRiskLevel.l1,
            required_permissions=["aws:ReadOnlyAccess"],
            mutability=ToolMutability.read,
            supported_modes=[PolicyMode.read_only, PolicyMode.plan_only, PolicyMode.review_first],
            tags=["cloud_inventory", "aws", "security_review", "cost_estimate"],
        ),
        Tool(
            id="iac.generate_terraform",
            name="iac.generate_terraform",
            description="Generate plan-only Terraform/OpenTofu artifacts for the active workload.",
            provider="terraform",
            category="iac",
            risk_level=ToolRiskLevel.l2,
            required_permissions=[],
            mutability=ToolMutability.plan,
            supported_modes=[PolicyMode.plan_only, PolicyMode.review_first],
            tags=["architecture_planning", "terraform", "saas_web_app", "ai_backend", "media_upload_app"],
        ),
        Tool(
            id="cost.estimate_monthly",
            name="cost.estimate_monthly",
            description="Estimate monthly cost ranges for the proposed architecture.",
            provider="internal",
            category="cost",
            risk_level=ToolRiskLevel.l1,
            required_permissions=[],
            mutability=ToolMutability.plan,
            supported_modes=[PolicyMode.plan_only, PolicyMode.review_first],
            tags=["cost_estimate", "budget", "saas_web_app", "ai_backend", "media_upload_app"],
        ),
        Tool(
            id="cost.analyze_spike",
            name="cost.analyze_spike",
            description="Analyze a cloud cost spike by comparing recent spend against 7/30/90-day baselines. Returns total delta, top root causes in Claim-Evidence format, affected services/regions, estimated monthly impact, and actionable recommendations.",
            provider="internal",
            category="cost",
            risk_level=ToolRiskLevel.l1,
            required_permissions=["aws:ReadOnlyAccess"],
            mutability=ToolMutability.read,
            supported_modes=[PolicyMode.read_only, PolicyMode.plan_only, PolicyMode.review_first],
            tags=["cost_analysis", "cost_spike", "finops", "root_cause", "recommendations"],
        ),
        Tool(
            id="security.review_plan",
            name="security.review_plan",
            description="Review the generated plan for IAM and public exposure risks.",
            provider="internal",
            category="security",
            risk_level=ToolRiskLevel.l2,
            required_permissions=[],
            mutability=ToolMutability.plan,
            supported_modes=[PolicyMode.plan_only, PolicyMode.review_first],
            tags=["security_review", "iam", "public_exposure"],
        ),
        Tool(
            id="governance.create_approval",
            name="governance.create_approval",
            description="Create a review-only approval request tied to a plan or risk finding.",
            provider="internal",
            category="approval",
            risk_level=ToolRiskLevel.l1,
            required_permissions=[],
            mutability=ToolMutability.plan,
            supported_modes=[PolicyMode.plan_only, PolicyMode.review_first],
            tags=["approval", "security_review", "architecture_planning"],
        ),
        Tool(
            id="aws.apply_terraform",
            name="aws.apply_terraform",
            description="Apply Terraform changes to AWS.",
            provider="aws",
            category="execution",
            risk_level=ToolRiskLevel.l5,
            required_permissions=["aws:Mutate"],
            mutability=ToolMutability.mutate,
            supported_modes=[PolicyMode.review_first],
            tags=["apply", "dangerous"],
        ),
        Tool(
            id="aws.delete_resource",
            name="aws.delete_resource",
            description="Delete an AWS resource directly.",
            provider="aws",
            category="execution",
            risk_level=ToolRiskLevel.l5,
            required_permissions=["aws:Delete"],
            mutability=ToolMutability.mutate,
            supported_modes=[PolicyMode.review_first],
            tags=["delete", "dangerous"],
        ),
    ]


def build_app_state(llm_client: LLMClient | None = None) -> AppState:
    store = InMemoryStore()
    organization = Organization(name="Default Organization")
    workspace = Workspace(
        organization_id=organization.id,
        name="Founding Workspace",
        policy_mode=PolicyMode(settings.policy_mode),
        balance=settings.default_balance,
    )
    user = User(organization_id=organization.id, workspace_id=workspace.id, email="founder@example.com")
    agent = Agent(workspace_id=workspace.id, name="Claude Code")

    store.organizations[organization.id] = organization
    store.workspaces[workspace.id] = workspace
    store.users[user.id] = user
    store.agents[agent.id] = agent
    for tool in _seed_tools():
        store.tool_registry[tool.id] = tool

    server_manager = ServerManager()
    if settings.mcp_enabled_providers.strip().lower() == "all":
        catalog_root = get_catalog_root()
        enabled_providers = sorted(
            d.name for d in catalog_root.iterdir() if catalog_root.exists() and d.is_dir() and (d / "servers.json").exists()
        ) if catalog_root.exists() else []
    else:
        enabled_providers = [p.strip() for p in settings.mcp_enabled_providers.split(",") if p.strip()]
    if settings.mcp_fail_on_missing_catalog and not enabled_providers:
        raise RuntimeError(f"No MCP provider catalogs were found under {get_catalog_root()}.")
    if not settings.mcp_auto_connect_servers:
        logger.warning(
            "MCP auto-connect is disabled; SmartMCP will expose only seeded/local tools until servers are connected manually: enabled_providers=%s",
            enabled_providers,
        )
    provider_catalog_service = ProviderCatalogService(enabled_provider_ids=enabled_providers)
    discovered_tool_count = 0
    for provider in enabled_providers:
        catalog_servers = load_catalog(provider=provider)
        for mcp_server in catalog_servers:
            store.mcp_servers[mcp_server.catalog_id] = mcp_server
            if settings.mcp_auto_connect_servers:
                server_manager.connect(mcp_server)
                discovered = server_manager.discover_tools(mcp_server)
                for tool in discovered:
                    store.tool_registry[tool.id] = tool
                discovered_tool_count += len(discovered)
    logger.info(
        "Initialized MCP provider catalogs: enabled_providers=%s catalog_servers=%s auto_connect=%s discovered_tools=%s seeded_tools=%s total_registry_tools=%s",
        enabled_providers,
        len(store.mcp_servers),
        settings.mcp_auto_connect_servers,
        discovered_tool_count,
        len(_seed_tools()),
        len(store.tool_registry),
    )

    available_provider_ids = provider_catalog_service.available_provider_ids()
    default_provider_id = provider_catalog_service.default_provider_id()
    intent_classifier = IntentClassifier(
        available_provider_ids=available_provider_ids,
        default_provider_id=default_provider_id,
    )

    service = ControlPlaneService(
        store=store,
        intent_classifier=intent_classifier,
        router=SmartToolRouter(policy_engine=PolicyEngine(), max_visible_tools=6),
        artifact_generator=ArtifactGenerator(),
        server_manager=server_manager,
        capsule_ttl_minutes=settings.capsule_ttl_minutes,
        default_workspace_id=workspace.id,
        default_user_id=user.id,
        default_agent_id=agent.id,
        default_organization_id=organization.id,
    )
    conversation_repo: ConversationRepo
    if settings.use_mongodb:
        mongo = MongoConversationRepo()
        conversation_repo = mongo
    else:
        mongo = None
        conversation_repo = InMemoryConversationRepo()
    streaming = StreamingChatService(
        conversation_repo=conversation_repo,
        control_plane=service,
    )
    if llm_client is None:
        llm_client = StaticLLMClient() if settings.llm_provider == "static" else OpenRouterLLMClient(settings)
    tool_context_orchestrator = ToolContextOrchestrator(
        store=store,
        control_plane=service,
        llm_client=llm_client,
        provider_catalog_service=provider_catalog_service,
    )
    billing = BillingSummary(
        workspace_id=workspace.id,
        balance=workspace.balance,
        restricted_mode=workspace.balance <= 0,
    )
    cost_spike_analyzer = CostSpikeAnalyzer(provider=InMemoryCostDataProvider())
    return AppState(
        service=service,
        streaming=streaming,
        conversation_repo=conversation_repo,
        billing=billing,
        tool_context_orchestrator=tool_context_orchestrator,
        llm_client=llm_client,
        cost_spike_analyzer=cost_spike_analyzer,
        mongo_repo=mongo,
    )
