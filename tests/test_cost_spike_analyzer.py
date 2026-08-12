"""Tests for Cloud Cost Spike Analyzer v1.

TDD: RED phase — these tests assert the desired behaviour before implementation exists.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from smart_mcp_control_plane.domain.cost_analysis import (
    ClaimEvidence,
    CostCause,
    CostDecomposition,
    CostPeriod,
    CostRecommendation,
    CostSpikeAnalysisRequest,
    CostSpikeAnalysisResult,
    ServiceCost,
)
from smart_mcp_control_plane.services.cost_spike_analyzer import (
    CostDataProvider,
    CostSpikeAnalyzer,
    InMemoryCostDataProvider,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _make_period(
    start_days_ago: int,
    end_days_ago: int,
    costs: list[ServiceCost] | None = None,
    label: str = "recent",
) -> CostPeriod:
    today = date.today()
    return CostPeriod(
        start_date=today - timedelta(days=start_days_ago),
        end_date=today - timedelta(days=end_days_ago),
        label=label,
        total_cost=sum(c.amount for c in costs) if costs else 0,
        total_previous=0,
        services=costs or [],
        regions=[],
        usage_types=[],
        tags=[],
    )


def _svc(name: str, amount: float) -> ServiceCost:
    return ServiceCost(service_name=name, amount=amount)


# ---------------------------------------------------------------------------
# RED tests
# ---------------------------------------------------------------------------


class TestCostPeriod:
    def test_creates_valid_period(self) -> None:
        period = _make_period(30, 0, costs=[_svc("EC2", 100), _svc("S3", 50)])
        assert period.total_cost == 150
        assert len(period.services) == 2


class TestCostSpikeAnalyzerBasic:
    def test_no_spike_when_costs_unchanged(self) -> None:
        provider = InMemoryCostDataProvider({
            "recent": _make_period(30, 0, costs=[_svc("EC2", 100), _svc("RDS", 200)], label="recent"),
            "baseline": _make_period(90, 60, costs=[_svc("EC2", 100), _svc("RDS", 200)], label="baseline"),
        })
        analyzer = CostSpikeAnalyzer(provider)
        req = CostSpikeAnalysisRequest(
            workspace_id="ws-1",
            current_period_key="recent",
            comparison_period_keys=["baseline"],
        )
        result = analyzer.analyze(req)
        assert result.total_delta == 0
        assert len(result.top_causes) <= 5
        for cause in result.top_causes:
            assert len(cause.evidence) > 0

    def test_detects_single_service_spike(self) -> None:
        provider = InMemoryCostDataProvider({
            "current": _make_period(7, 0, costs=[
                _svc("EC2", 500), _svc("S3", 100), _svc("RDS", 200),
            ], label="current"),
            "baseline": _make_period(90, 83, costs=[
                _svc("EC2", 200), _svc("S3", 100), _svc("RDS", 200),
            ], label="baseline"),
        })
        analyzer = CostSpikeAnalyzer(provider)
        req = CostSpikeAnalysisRequest(
            workspace_id="ws-1",
            current_period_key="current",
            comparison_period_keys=["baseline"],
        )
        result = analyzer.analyze(req)
        assert result.total_delta > 0
        ec2_causes = [c for c in result.top_causes if "EC2" in c.claim.upper() or "ec2" in c.claim.lower()]
        assert len(ec2_causes) >= 1

    def test_ranks_causes_by_impact(self) -> None:
        provider = InMemoryCostDataProvider({
            "now": _make_period(30, 0, costs=[
                _svc("EC2", 600), _svc("RDS", 450), _svc("Lambda", 250),
            ], label="now"),
            "before": _make_period(90, 60, costs=[
                _svc("EC2", 300), _svc("RDS", 200), _svc("Lambda", 200),
            ], label="before"),
        })
        analyzer = CostSpikeAnalyzer(provider)
        req = CostSpikeAnalysisRequest(
            workspace_id="ws-1",
            current_period_key="now",
            comparison_period_keys=["before"],
        )
        result = analyzer.analyze(req)
        impacts = [c.impact_amount for c in result.top_causes]
        assert impacts == sorted(impacts, reverse=True)

    def test_claim_evidence_format(self) -> None:
        provider = InMemoryCostDataProvider({
            "cur": _make_period(7, 0, costs=[_svc("EC2", 500)], label="cur"),
            "ref": _make_period(90, 83, costs=[_svc("EC2", 100)], label="ref"),
        })
        analyzer = CostSpikeAnalyzer(provider)
        req = CostSpikeAnalysisRequest(
            workspace_id="ws-1",
            current_period_key="cur",
            comparison_period_keys=["ref"],
        )
        result = analyzer.analyze(req)
        for cause in result.top_causes:
            assert isinstance(cause.claim, str) and len(cause.claim) > 0
            assert isinstance(cause.evidence, list) and len(cause.evidence) > 0
            for ev in cause.evidence:
                assert isinstance(ev, ClaimEvidence)
                assert len(ev.description) > 0

    def test_includes_confidence_level(self) -> None:
        provider = InMemoryCostDataProvider({
            "a": _make_period(30, 0, costs=[_svc("EC2", 100)], label="a"),
            "b": _make_period(90, 60, costs=[_svc("EC2", 80)], label="b"),
        })
        analyzer = CostSpikeAnalyzer(provider)
        req = CostSpikeAnalysisRequest(
            workspace_id="ws-1",
            current_period_key="a",
            comparison_period_keys=["b"],
        )
        result = analyzer.analyze(req)
        for cause in result.top_causes:
            assert 0.0 <= cause.confidence <= 1.0

    def test_no_causes_without_delta(self) -> None:
        provider = InMemoryCostDataProvider({
            "p1": _make_period(7, 0, costs=[_svc("EC2", 0)], label="p1"),
            "p2": _make_period(90, 83, costs=[_svc("EC2", 0)], label="p2"),
        })
        analyzer = CostSpikeAnalyzer(provider)
        req = CostSpikeAnalysisRequest(
            workspace_id="ws-1",
            current_period_key="p1",
            comparison_period_keys=["p2"],
        )
        result = analyzer.analyze(req)
        assert result.total_delta == 0
        assert all(c.impact_amount != 0 for c in result.top_causes) or len(result.top_causes) == 0


class TestCostDecomposition:
    def test_decomposes_by_service(self) -> None:
        provider = InMemoryCostDataProvider({
            "now": _make_period(30, 0, costs=[
                _svc("EC2", 200), _svc("S3", 150), _svc("RDS", 100),
            ], label="now"),
            "before": _make_period(90, 60, costs=[
                _svc("EC2", 100), _svc("S3", 100), _svc("RDS", 100),
            ], label="before"),
        })
        analyzer = CostSpikeAnalyzer(provider)
        req = CostSpikeAnalysisRequest(
            workspace_id="ws-1",
            current_period_key="now",
            comparison_period_keys=["before"],
        )
        result = analyzer.analyze(req)
        svc_names = {s.service_name for s in result.decomposition.services}
        assert {"EC2", "S3", "RDS"}.issubset(svc_names)
        ec2 = next(s for s in result.decomposition.services if s.service_name == "EC2")
        assert ec2.delta > 0

    def test_decomposes_by_region(self) -> None:
        from smart_mcp_control_plane.domain.cost_analysis import RegionCost
        provider = InMemoryCostDataProvider({
            "now": _make_period(30, 0, costs=[_svc("EC2", 200)], label="now"),
            "before": _make_period(90, 60, costs=[_svc("EC2", 100)], label="before"),
        })
        provider._periods["now"].regions = [
            RegionCost(region_name="us-east-1", amount=160),
            RegionCost(region_name="eu-west-1", amount=40),
        ]
        provider._periods["before"].regions = [
            RegionCost(region_name="us-east-1", amount=80),
            RegionCost(region_name="eu-west-1", amount=20),
        ]
        analyzer = CostSpikeAnalyzer(provider)
        req = CostSpikeAnalysisRequest(
            workspace_id="ws-1",
            current_period_key="now",
            comparison_period_keys=["before"],
        )
        result = analyzer.analyze(req)
        assert len(result.decomposition.regions) >= 1


class TestRecommendations:
    def test_provides_savings_recommendations(self) -> None:
        provider = InMemoryCostDataProvider({
            "a": _make_period(7, 0, costs=[_svc("EC2", 500), _svc("EBS", 200)], label="a"),
            "b": _make_period(90, 83, costs=[_svc("EC2", 200), _svc("EBS", 100)], label="b"),
        })
        analyzer = CostSpikeAnalyzer(provider)
        req = CostSpikeAnalysisRequest(
            workspace_id="ws-1",
            current_period_key="a",
            comparison_period_keys=["b"],
        )
        result = analyzer.analyze(req)
        assert len(result.recommendations) >= 1
        for rec in result.recommendations:
            assert isinstance(rec, CostRecommendation)
            assert len(rec.description) > 0
            assert rec.potential_savings >= 0


class TestCostDataProvider:
    def test_in_memory_provider_returns_stored_data(self) -> None:
        p = _make_period(7, 0, costs=[_svc("EC2", 100)], label="test")
        provider = InMemoryCostDataProvider({"test": p})
        result = provider.get_period("test")
        assert result is not None
        assert result.label == "test"
        assert result.total_cost == 100

    def test_in_memory_provider_returns_none_for_missing(self) -> None:
        provider = InMemoryCostDataProvider({})
        assert provider.get_period("missing") is None
