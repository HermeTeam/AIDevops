"""Cloud Cost Spike Analyzer — core logic for v1.

Implements:
- Period comparison (7/30/90 day)
- Decomposition by service, region, usage type, tag
- Root-cause ranking
- Claim → Evidence generation
- Monthly impact estimation
- Recommendations
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import UTC, date, datetime

from smart_mcp_control_plane.domain.cost_analysis import (
    ClaimEvidence,
    CostCause,
    CostDecomposition,
    CostPeriod,
    CostRecommendation,
    CostSpikeAnalysisRequest,
    CostSpikeAnalysisResult,
    RegionCost,
    ServiceCost,
    TagCost,
    UsageTypeCost,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data provider interface (Cost Explorer abstraction)
# ---------------------------------------------------------------------------


class CostDataProvider(ABC):
    """Abstract data source for cost periods — plug in Cost Explorer, CSV, or mocks."""

    @abstractmethod
    def get_period(self, key: str) -> CostPeriod | None: ...


class InMemoryCostDataProvider(CostDataProvider):
    """In-memory provider for testing and local runs."""

    def __init__(self, periods: dict[str, CostPeriod] | None = None) -> None:
        self._periods: dict[str, CostPeriod] = dict(periods) if periods else {}

    def get_period(self, key: str) -> CostPeriod | None:
        return self._periods.get(key)


# ---------------------------------------------------------------------------
# Decomposition helpers
# ---------------------------------------------------------------------------


def _compute_service_deltas(current: CostPeriod, previous: CostPeriod) -> list[ServiceCost]:
    prev_map = {s.service_name: s.amount for s in previous.services}
    result: list[ServiceCost] = []
    for svc in current.services:
        prev_amount = prev_map.get(svc.service_name, 0.0)
        delta = svc.amount - prev_amount
        delta_pct = (delta / prev_amount * 100) if prev_amount > 0 else None
        result.append(ServiceCost(
            service_name=svc.service_name,
            amount=svc.amount,
            previous_amount=prev_amount,
            delta=delta,
            delta_pct=delta_pct,
        ))
    cur_names = {s.service_name for s in current.services}
    for s_name, s_amt in prev_map.items():
        if s_name not in cur_names:
            result.append(ServiceCost(
                service_name=s_name,
                amount=0.0,
                previous_amount=s_amt,
                delta=-s_amt,
                delta_pct=-100.0,
            ))
    return result


def _compute_region_deltas(current: CostPeriod, previous: CostPeriod) -> list[RegionCost]:
    prev_map = {r.region_name: r.amount for r in previous.regions}
    result: list[RegionCost] = []
    for reg in current.regions:
        prev_amount = prev_map.get(reg.region_name, 0.0)
        delta = reg.amount - prev_amount
        delta_pct = (delta / prev_amount * 100) if prev_amount > 0 else None
        result.append(RegionCost(
            region_name=reg.region_name,
            amount=reg.amount,
            previous_amount=prev_amount,
            delta=delta,
            delta_pct=delta_pct,
        ))
    cur_names = {r.region_name for r in current.regions}
    for r_name, r_amt in prev_map.items():
        if r_name not in cur_names:
            result.append(RegionCost(
                region_name=r_name,
                amount=0.0,
                previous_amount=r_amt,
                delta=-r_amt,
                delta_pct=-100.0,
            ))
    return result


def _compute_usage_type_deltas(current: CostPeriod, previous: CostPeriod) -> list[UsageTypeCost]:
    prev_map = {u.usage_type: u.amount for u in previous.usage_types}
    result: list[UsageTypeCost] = []
    for u in current.usage_types:
        prev_amount = prev_map.get(u.usage_type, 0.0)
        result.append(UsageTypeCost(
            usage_type=u.usage_type,
            amount=u.amount,
            previous_amount=prev_amount,
            delta=u.amount - prev_amount,
        ))
    return result


def _compute_tag_deltas(current: CostPeriod, previous: CostPeriod) -> list[TagCost]:
    prev_map = {(t.tag_key, t.tag_value): t.amount for t in previous.tags}
    result: list[TagCost] = []
    for t in current.tags:
        prev_amount = prev_map.get((t.tag_key, t.tag_value), 0.0)
        result.append(TagCost(
            tag_key=t.tag_key,
            tag_value=t.tag_value,
            amount=t.amount,
            previous_amount=prev_amount,
            delta=t.amount - prev_amount,
        ))
    return result


def _build_decomposition(current: CostPeriod, previous: CostPeriod) -> CostDecomposition:
    return CostDecomposition(
        services=_compute_service_deltas(current, previous),
        regions=_compute_region_deltas(current, previous),
        usage_types=_compute_usage_type_deltas(current, previous),
        tags=_compute_tag_deltas(current, previous),
    )


# ---------------------------------------------------------------------------
# Root cause & recommendations
# ---------------------------------------------------------------------------


def _rank_causes(
    decomposition: CostDecomposition,
    current_period: CostPeriod,
    previous_period: CostPeriod,
    max_causes: int,
) -> list[CostCause]:
    candidates: list[tuple[str, float, ClaimEvidence, str, str]] = []

    for svc in sorted(decomposition.services, key=lambda s: abs(s.delta), reverse=True):
        if abs(svc.delta) < 0.01:
            continue
        direction = "increased" if svc.delta > 0 else "decreased"
        claim = f"{svc.service_name} costs {direction} by ${abs(svc.delta):.2f}"
        evidence = ClaimEvidence(
            description=f"{svc.service_name} changed from ${svc.previous_amount:.2f} to ${svc.amount:.2f} "
                         f"(Δ${svc.delta:+.2f})",
            source="cost_explorer",
            metric=f"{svc.service_name}.cost",
            value=svc.delta,
        )
        candidates.append((claim, svc.delta, evidence, svc.service_name, ""))

    for reg in sorted(decomposition.regions, key=lambda r: abs(r.delta), reverse=True):
        if abs(reg.delta) < 0.01:
            continue
        direction = "increased" if reg.delta > 0 else "decreased"
        claim = f"Costs in {reg.region_name} {direction} by ${abs(reg.delta):.2f}"
        evidence = ClaimEvidence(
            description=f"{reg.region_name} changed from ${reg.previous_amount:.2f} to ${reg.amount:.2f} "
                         f"(Δ${reg.delta:+.2f})",
            source="cost_explorer",
            metric=f"{reg.region_name}.cost",
            value=reg.delta,
        )
        candidates.append((claim, reg.delta, evidence, "", reg.region_name))

    candidates.sort(key=lambda x: abs(x[1]), reverse=True)
    causes: list[CostCause] = []
    for idx, (claim, impact, evidence, svc_name, region_name) in enumerate(candidates[:max_causes]):
        total = abs(current_period.total_cost) + 0.01
        causes.append(CostCause(
            rank=idx + 1,
            claim=claim,
            evidence=[evidence],
            impact_amount=impact,
            impact_pct=round(abs(impact) / total * 100, 2),
            confidence=0.8 if abs(impact) > 1 else 0.5,
            affected_services=[svc_name] if svc_name else [],
            affected_regions=[region_name] if region_name else [],
            affected_resources=[],
        ))
    return causes


def _estimate_monthly_impact(current: CostPeriod, comparison: CostPeriod) -> float | None:
    current_days = (current.end_date - current.start_date).days
    comparison_days = (comparison.end_date - comparison.start_date).days
    if current_days < 1 or comparison_days < 1:
        return None
    daily_extra = (current.total_cost - comparison.total_cost) / current_days
    return round(daily_extra * 30, 2)


def _generate_recommendations(
    causes: list[CostCause],
    decomposition: CostDecomposition,
) -> list[CostRecommendation]:
    recs: list[CostRecommendation] = []
    for cause in causes:
        if cause.impact_amount > 0:
            svc_list = ", ".join(cause.affected_services) if cause.affected_services else "this service"
            recs.append(CostRecommendation(
                description=f"Investigate {svc_list} usage patterns for rightsizing opportunities",
                potential_savings=round(cause.impact_amount * 0.15, 2),
                savings_pct=15.0,
                category="rightsizing",
            ))
    high_growth = [s for s in decomposition.services if s.delta > 0 and s.amount > 50]
    if high_growth:
        recs.append(CostRecommendation(
            description="Consider Reserved Instances or Savings Plans for stable workloads showing sustained growth",
            potential_savings=round(sum(s.amount * 0.3 for s in high_growth), 2),
            savings_pct=30.0,
            category="commitment",
            effort="high",
        ))
    recs.append(CostRecommendation(
        description="Review idle and underutilized resources (EBS volumes, elastic IPs, idle load balancers)",
        potential_savings=round(abs(sum(c.impact_amount for c in causes)) * 0.05, 2),
        savings_pct=5.0,
        category="cleanup",
        effort="low",
    ))
    return recs


def _compute_confidence(causes: list[CostCause], total_delta: float) -> float:
    if abs(total_delta) < 0.01:
        return 1.0
    explained = sum(abs(c.impact_amount) for c in causes)
    coverage = min(explained / abs(total_delta), 1.0)
    avg_cause_confidence = sum(c.confidence for c in causes) / max(len(causes), 1)
    return round((coverage * 0.7 + avg_cause_confidence * 0.3), 4)


# ---------------------------------------------------------------------------
# Main analyzer
# ---------------------------------------------------------------------------


class CostSpikeAnalyzer:
    def __init__(self, provider: CostDataProvider) -> None:
        self._provider = provider

    def analyze(self, request: CostSpikeAnalysisRequest) -> CostSpikeAnalysisResult:
        current = self._provider.get_period(request.current_period_key)
        if current is None:
            raise ValueError(f"Current period '{request.current_period_key}' not found in data provider.")

        comparisons: list[CostPeriod] = []
        for key in request.comparison_period_keys:
            period = self._provider.get_period(key)
            if period is not None:
                comparisons.append(period)

        if not comparisons:
            raise ValueError("No comparison periods found.")

        baseline = comparisons[0]
        total_delta = current.total_cost - baseline.total_cost
        total_delta_pct = (
            (total_delta / baseline.total_cost * 100)
            if baseline.total_cost > 0
            else None
        )

        decomposition = _build_decomposition(current, baseline)
        causes = _rank_causes(decomposition, current, baseline, request.max_causes)
        monthly_impact = _estimate_monthly_impact(current, baseline)
        recommendations = _generate_recommendations(causes, decomposition)
        overall_confidence = _compute_confidence(causes, total_delta)

        return CostSpikeAnalysisResult(
            workspace_id=request.workspace_id,
            current_period=current,
            comparison_periods=comparisons,
            total_delta=total_delta,
            total_delta_pct=round(total_delta_pct, 2) if total_delta_pct is not None else None,
            decomposition=decomposition,
            top_causes=causes,
            estimated_monthly_impact=monthly_impact,
            recommendations=recommendations,
            confidence=overall_confidence,
        )
