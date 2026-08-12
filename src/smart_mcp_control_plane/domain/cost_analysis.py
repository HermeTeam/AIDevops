"""Domain models for Cloud Cost Spike Analyzer v1."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import uuid4

from pydantic import BaseModel, Field


class ServiceCost(BaseModel):
    service_name: str
    amount: float
    previous_amount: float = 0.0
    delta: float = 0.0
    delta_pct: float | None = None


class RegionCost(BaseModel):
    region_name: str
    amount: float
    previous_amount: float = 0.0
    delta: float = 0.0
    delta_pct: float | None = None


class UsageTypeCost(BaseModel):
    usage_type: str
    amount: float
    previous_amount: float = 0.0
    delta: float = 0.0


class TagCost(BaseModel):
    tag_key: str
    tag_value: str
    amount: float
    previous_amount: float = 0.0
    delta: float = 0.0


class CostDecomposition(BaseModel):
    services: list[ServiceCost] = Field(default_factory=list)
    regions: list[RegionCost] = Field(default_factory=list)
    usage_types: list[UsageTypeCost] = Field(default_factory=list)
    tags: list[TagCost] = Field(default_factory=list)


class CostPeriod(BaseModel):
    start_date: date
    end_date: date
    label: str
    total_cost: float
    total_previous: float = 0.0
    services: list[ServiceCost] = Field(default_factory=list)
    regions: list[RegionCost] = Field(default_factory=list)
    usage_types: list[UsageTypeCost] = Field(default_factory=list)
    tags: list[TagCost] = Field(default_factory=list)


class ClaimEvidence(BaseModel):
    description: str
    source: str = "cost_explorer"
    metric: str | None = None
    value: float | None = None


class CostCause(BaseModel):
    rank: int
    claim: str
    evidence: list[ClaimEvidence] = Field(default_factory=list)
    impact_amount: float
    impact_pct: float
    confidence: float = Field(ge=0.0, le=1.0)
    affected_services: list[str] = Field(default_factory=list)
    affected_regions: list[str] = Field(default_factory=list)
    affected_resources: list[str] = Field(default_factory=list)


class CostRecommendation(BaseModel):
    description: str
    potential_savings: float = 0.0
    savings_pct: float | None = None
    effort: str = "medium"
    category: str = "optimization"


class CostSpikeAnalysisRequest(BaseModel):
    workspace_id: str
    current_period_key: str = "last_7_days"
    comparison_period_keys: list[str] = Field(default_factory=lambda: ["last_30_days", "last_90_days"])
    decomposition_dimensions: list[str] = Field(default_factory=lambda: ["service", "region", "usage_type", "tag"])
    max_causes: int = Field(default=5, ge=1, le=10)


class CostSpikeAnalysisResult(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    workspace_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    current_period: CostPeriod
    comparison_periods: list[CostPeriod] = Field(default_factory=list)
    total_delta: float
    total_delta_pct: float | None = None
    decomposition: CostDecomposition = Field(default_factory=CostDecomposition)
    top_causes: list[CostCause] = Field(default_factory=list)
    estimated_monthly_impact: float | None = None
    recommendations: list[CostRecommendation] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
