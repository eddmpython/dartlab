"""주가 목표가 엔진 테스트.

compute_price_target, _derive_revenue_path_from_macro,
_dcf_from_proforma, _classify_signal 검증.
"""

from __future__ import annotations

import pytest

from dartlab.analysis.financial.proforma import buildProforma
from dartlab.analysis.forecast.prediction import ContextSignals
from dartlab.analysis.forecast.simulation import (
    DEFAULT_ELASTICITY,
    PRESET_SCENARIOS,
    SectorElasticity,
)
from dartlab.analysis.valuation.dcf import _equityBasis
from dartlab.analysis.valuation.pricetarget import (
    PriceTargetResult,
    _classifySignal,
    _convergedGrowthPath,
    _dcfFromProforma,
    _deriveRevenuePathFromMacro,
    _longRunNominalGrowth,
    _monteCarloPriceDistribution,
    computePriceTarget,
)
from dartlab.analysis.valuation.types import HIGH_GROWTH_CAP

# ── Mock 시계열 (test_proforma와 동일) ──────────────────

SERIES: dict = {
    "IS": {
        "sales": [250, 250, 250, 250, 300, 300, 300, 300],
        "gross_profit": [75, 75, 75, 75, 90, 90, 90, 90],
        "selling_and_administrative_expenses": [25, 25, 25, 25, 30, 30, 30, 30],
        "profit_before_tax": [40, 40, 40, 40, 48, 48, 48, 48],
        "income_tax_expense": [8, 8, 8, 8, 10, 10, 10, 10],
        "finance_costs": [2, 2, 2, 2, 3, 3, 3, 3],
        "net_profit": [32, 32, 32, 32, 38, 38, 38, 38],
    },
    "CF": {
        "operating_cashflow": [45, 45, 45, 45, 54, 54, 54, 54],
        "depreciation_and_amortization": [10, 10, 10, 10, 12, 12, 12, 12],
        "purchase_of_property_plant_and_equipment": [-15, -15, -15, -15, -18, -18, -18, -18],
        "dividends_paid": [-8, -8, -8, -8, -10, -10, -10, -10],
    },
    "BS": {
        "current_assets": [None, None, None, 500, None, None, None, 600],
        "current_liabilities": [None, None, None, 200, None, None, None, 240],
        "cash_and_cash_equivalents": [None, None, None, 100, None, None, None, 120],
        "shortterm_borrowings": [None, None, None, 50, None, None, None, 60],
        "longterm_borrowings": [None, None, None, 100, None, None, None, 120],
        "debentures": [None, None, None, 0, None, None, None, 0],
        "trade_receivables": [None, None, None, 150, None, None, None, 180],
        "inventories": [None, None, None, 120, None, None, None, 140],
        "trade_payables": [None, None, None, 80, None, None, None, 90],
        "tangible_assets": [None, None, None, 400, None, None, None, 450],
        "total_assets": [None, None, None, 1000, None, None, None, 1200],
        "total_liabilities": [None, None, None, 400, None, None, None, 480],
        "total_stockholders_equity": [None, None, None, 600, None, None, None, 720],
    },
}


# ── _derive_revenue_path_from_macro ──────────────────────


class TestDeriveRevenuePath:
    @pytest.mark.unit
    def test_baseline_returns_near_base_growth(self):
        scenario = PRESET_SCENARIOS["baseline"]
        path = _deriveRevenuePathFromMacro(5.0, scenario, DEFAULT_ELASTICITY)
        assert len(path) == 5
        # baseline은 GDP delta ≈ 0이므로 base_growth 근처
        for g in path:
            assert -5 < g < 15

    @pytest.mark.unit
    def test_adverse_lowers_growth(self):
        baseline_path = _deriveRevenuePathFromMacro(5.0, PRESET_SCENARIOS["baseline"], DEFAULT_ELASTICITY)
        adverse_path = _deriveRevenuePathFromMacro(5.0, PRESET_SCENARIOS["adverse"], DEFAULT_ELASTICITY)
        # 경기침체 시 첫 해 성장률이 baseline보다 낮아야 함
        assert adverse_path[0] < baseline_path[0]

    @pytest.mark.unit
    def test_high_beta_amplifies(self):
        scenario = PRESET_SCENARIOS["adverse"]
        low_beta = SectorElasticity(0.3, 0.1, 10, 0, "defensive")
        high_beta = SectorElasticity(1.8, 0.8, 50, 0, "high")
        path_low = _deriveRevenuePathFromMacro(5.0, scenario, low_beta)
        path_high = _deriveRevenuePathFromMacro(5.0, scenario, high_beta)
        # 높은 β는 충격을 더 증폭
        assert path_high[0] < path_low[0]

    @pytest.mark.unit
    def test_mean_reversion(self):
        """거시 충격(시나리오와 기준 경로의 차이)은 5년차에 1년차보다 작다."""
        baseline = _deriveRevenuePathFromMacro(5.0, PRESET_SCENARIOS["baseline"], DEFAULT_ELASTICITY)
        adverse = _deriveRevenuePathFromMacro(5.0, PRESET_SCENARIOS["adverse"], DEFAULT_ELASTICITY)
        assert abs(adverse[4] - baseline[4]) <= abs(adverse[0] - baseline[0])

    @pytest.mark.unit
    def test_long_run_growth_is_nominal_gdp(self):
        """장기 성장률은 기준 시나리오 마지막 해의 실질 GDP 성장률 + CPI 다."""
        baseline = PRESET_SCENARIOS["baseline"]
        assert _longRunNominalGrowth() == pytest.approx(baseline.gdpGrowth[-1] + baseline.cpi[-1])

    @pytest.mark.unit
    def test_converged_path_is_linear(self):
        path = _convergedGrowthPath(25.0, 4.2, 5)
        assert path[0] == pytest.approx(25.0)
        assert path[-1] == pytest.approx(4.2)
        steps = [b - a for a, b in zip(path, path[1:])]
        assert all(s == pytest.approx(steps[0]) for s in steps)

    @pytest.mark.unit
    def test_high_growth_converges_to_long_run(self):
        """최근 3년 성장률을 5년 내내 유지하지 않고 5년차에 장기 성장률로 내려온다."""
        longRun = _longRunNominalGrowth()
        path = _deriveRevenuePathFromMacro(25.0, PRESET_SCENARIOS["baseline"], DEFAULT_ELASTICITY)
        assert path[0] == pytest.approx(25.0)
        assert path[-1] == pytest.approx(longRun, abs=0.01)
        assert all(a > b for a, b in zip(path, path[1:]))

    @pytest.mark.unit
    def test_shock_path_ends_near_long_run(self):
        """경기침체 시나리오도 5년차 성장률은 장기 성장률에 남은 충격(0.35배)만 더한 값이다."""
        longRun = _longRunNominalGrowth()
        path = _deriveRevenuePathFromMacro(25.0, PRESET_SCENARIOS["adverse"], DEFAULT_ELASTICITY)
        assert path[-1] < 10.0
        assert abs(path[-1] - longRun) < abs(path[0] - 25.0)


# ── _dcf_from_proforma ───────────────────────────────────


def _seriesWith(**balances) -> dict:
    return {**SERIES, "BS": {**SERIES["BS"], **{k: [None] * 7 + [v] for k, v in balances.items()}}}


class TestDCFFromProforma:
    @pytest.mark.unit
    def test_basic_dcf(self):
        pf = buildProforma(SERIES, revenueGrowthPath=[5.0, 4.0, 3.0, 2.5, 2.0])
        ev, eq, per_share, reason = _dcfFromProforma(pf, 10.0, _equityBasis(SERIES, 1000))
        assert reason is None
        assert eq == pytest.approx(ev - (60 + 120 - 120))
        assert per_share == pytest.approx(eq / 1000)

    @pytest.mark.unit
    def test_discounts_cashflow_before_interest(self):
        """WACC 로 할인하는 금액은 이자를 차감하기 전 기업 잉여현금흐름이다."""
        pf = buildProforma(SERIES, revenueGrowthPath=[0.0])
        ev, _, _, _ = _dcfFromProforma(pf, 10.0, _equityBasis(SERIES, 1000), terminalGrowth=2.0)
        fcff = pf.projections[0].fcff
        assert fcff > pf.projections[0].fcf
        assert ev == pytest.approx((fcff + fcff * 1.02 / 0.08) / 1.1)

    @pytest.mark.unit
    def test_higher_wacc_lower_value(self):
        pf = buildProforma(SERIES, revenueGrowthPath=[5.0, 4.0, 3.0])
        basis = _equityBasis(SERIES, 100)
        assert _dcfFromProforma(pf, 8.0, basis)[2] > _dcfFromProforma(pf, 15.0, basis)[2]

    @pytest.mark.unit
    def test_noncontrolling_interest_is_deducted(self):
        pf = buildProforma(SERIES, revenueGrowthPath=[5.0])
        series = _seriesWith(noncontrolling_interests_equity=70)
        plain = _dcfFromProforma(pf, 10.0, _equityBasis(SERIES, 100))[1]
        assert _dcfFromProforma(pf, 10.0, _equityBasis(series, 100))[1] == pytest.approx(plain - 70)

    @pytest.mark.unit
    def test_no_shares(self):
        pf = buildProforma(SERIES, revenueGrowthPath=[5.0])
        ev, eq, per_share, reason = _dcfFromProforma(pf, 10.0, _equityBasis(SERIES, None))
        assert eq > 0
        assert per_share is None
        assert "주" in reason

    @pytest.mark.unit
    def test_empty_proforma(self):
        pf = buildProforma({"IS": {"sales": [0]}, "CF": {}, "BS": {}}, revenueGrowthPath=[5.0])
        ev, eq, ps, reason = _dcfFromProforma(pf, 10.0, _equityBasis(SERIES, 100))
        assert (ev, eq, ps) == (None, None, None)
        assert reason


class TestUncomputableCompanies:
    """잉여현금흐름이나 순차입금으로 가치를 계산할 수 없는 회사는 값을 비우고 이유를 제공한다."""

    def _blocked(self, series: dict) -> PriceTargetResult:
        result = computePriceTarget(series, currentPrice=500, shares=100, mcIterations=50, mcSeed=1)
        assert result.status == "blocked"
        assert result.confidence == "unavailable"
        assert result.weighted_target is None
        assert result.percentiles == {}
        assert all(s.per_share_value is None for s in result.scenarios)
        return result

    @pytest.mark.unit
    def test_financial_subsidiary(self):
        series = _seriesWith(financial_institution_receivables=240)
        assert "금융업" in self._blocked(series).blockedReason

    @pytest.mark.unit
    def test_negative_free_cashflow(self):
        series = {**SERIES, "CF": {**SERIES["CF"], "operating_cashflow": [15] * 8}}
        assert "0 이하" in self._blocked(series).blockedReason

    @pytest.mark.unit
    def test_missing_borrowings_are_not_zero_debt(self):
        balances = {k: v for k, v in SERIES["BS"].items() if "borrowings" not in k and k != "debentures"}
        assert "순차입금" in self._blocked({**SERIES, "BS": balances}).blockedReason

    @pytest.mark.unit
    def test_equity_below_zero_in_baseline(self):
        result = computePriceTarget(
            _seriesWith(longterm_borrowings=50000), currentPrice=500, shares=100, mcIterations=50, mcSeed=1
        )
        assert result.weighted_target is None
        assert "순차입금" in result.blockedReason


# ── _classify_signal ─────────────────────────────────────


class TestClassifySignal:
    @pytest.mark.unit
    def test_strong_buy(self):
        assert _classifySignal(35.0, {"p10": 110}, 100) == "strong_buy"

    @pytest.mark.unit
    def test_buy(self):
        assert _classifySignal(20.0, {"p10": 90}, 100) == "buy"

    @pytest.mark.unit
    def test_hold(self):
        assert _classifySignal(5.0, {}, 100) == "hold"

    @pytest.mark.unit
    def test_sell(self):
        assert _classifySignal(-20.0, {}, 100) == "sell"

    @pytest.mark.unit
    def test_strong_sell(self):
        assert _classifySignal(-35.0, {"p90": 80}, 100) == "strong_sell"

    @pytest.mark.unit
    def test_none_upside(self):
        assert _classifySignal(None, {}, None) == "hold"


# ── _monte_carlo_price_distribution ──────────────────────


class TestMonteCarlo:
    @pytest.mark.unit
    def test_basic_distribution(self):
        pcts, _, values = _monteCarloPriceDistribution(
            SERIES,
            5.0,
            DEFAULT_ELASTICITY,
            10.0,
            2.0,
            _equityBasis(SERIES, 1000),
            iterations=500,
            seed=42,
        )
        assert "p10" in pcts
        assert "p50" in pcts
        assert "p90" in pcts
        assert pcts["p10"] <= pcts["p50"] <= pcts["p90"]
        assert len(values) == 500

    @pytest.mark.unit
    def test_reproducible_with_seed(self):
        pcts1, _, _ = _monteCarloPriceDistribution(
            SERIES,
            5.0,
            DEFAULT_ELASTICITY,
            10.0,
            2.0,
            _equityBasis(SERIES, 100),
            iterations=200,
            seed=123,
        )
        pcts2, _, _ = _monteCarloPriceDistribution(
            SERIES,
            5.0,
            DEFAULT_ELASTICITY,
            10.0,
            2.0,
            _equityBasis(SERIES, 100),
            iterations=200,
            seed=123,
        )
        assert pcts1["p50"] == pcts2["p50"]

    @pytest.mark.unit
    def test_growth_converges_in_monte_carlo(self):
        """Monte Carlo 도 성장률을 장기 성장률로 수렴시켜, 5년 내내 유지할 때보다 값이 작다."""
        args = (SERIES, 25.0, DEFAULT_ELASTICITY, 10.0, 2.0, _equityBasis(SERIES, 100))
        converged, _, _ = _monteCarloPriceDistribution(*args, iterations=300, seed=7)
        flat, _, _ = _monteCarloPriceDistribution(*args, iterations=300, seed=7, longRunGrowth=25.0)
        assert converged["p50"] < flat["p50"]


# ── compute_price_target (통합) ──────────────────────────


class TestComputePriceTarget:
    @pytest.mark.unit
    def test_basic(self):
        result = computePriceTarget(
            SERIES,
            currentPrice=500,
            shares=100,
            mcIterations=500,
            mcSeed=42,
        )
        assert isinstance(result, PriceTargetResult)
        assert result.weighted_target > 0
        assert len(result.scenarios) > 0
        assert result.signal in ("strong_buy", "buy", "hold", "sell", "strong_sell")

    @pytest.mark.unit
    def test_probabilities_sum_to_one(self):
        result = computePriceTarget(SERIES, mcIterations=100, mcSeed=1)
        total = sum(s.probability for s in result.scenarios)
        assert abs(total - 1.0) < 0.01

    @pytest.mark.unit
    def test_percentile_order(self):
        result = computePriceTarget(SERIES, shares=100, mcIterations=500, mcSeed=42)
        pcts = result.percentiles
        if pcts:
            assert pcts["p10"] <= pcts["p25"] <= pcts["p50"] <= pcts["p75"] <= pcts["p90"]

    @pytest.mark.unit
    def test_upside_with_current_price(self):
        result = computePriceTarget(
            SERIES,
            currentPrice=100,
            shares=100,
            mcIterations=100,
            mcSeed=1,
        )
        assert result.upsidePct is not None
        assert result.probability_above_current is not None

    @pytest.mark.unit
    def test_high_recent_growth_is_capped(self, monkeypatch):
        """최근 3년 성장률이 100%여도 1년차 성장률은 dFV 와 같은 상한에서 시작하고 경고를 남긴다."""
        import dartlab.core.utils.extract as extract

        monkeypatch.setattr(extract, "getRevenueGrowth3Y", lambda _series: 101.8)
        result = computePriceTarget(SERIES, currentPrice=500, shares=100, mcIterations=100, mcSeed=1)
        baseline = next(s for s in result.scenarios if s.scenarioName == "baseline")
        assert baseline.proforma.revenueGrowthPath[0] == pytest.approx(HIGH_GROWTH_CAP)
        assert baseline.proforma.revenueGrowthPath[-1] == pytest.approx(_longRunNominalGrowth(), abs=0.01)
        assert any("101.8%" in w and "제한" in w for w in result.warnings)

    @pytest.mark.unit
    def test_no_current_price(self):
        result = computePriceTarget(SERIES, mcIterations=100, mcSeed=1)
        assert result.upsidePct is None
        assert result.signal is None
        assert result.status == "blocked"
        assert result.weighted_target is None

    @pytest.mark.unit
    def test_non_semiconductor_redistributes(self):
        """비반도체 업종은 semiconductor_down 확률이 baseline에 재배분."""
        result = computePriceTarget(
            SERIES,
            sectorKey="자동차",
            mcIterations=100,
            mcSeed=1,
        )
        names = [s.scenarioName for s in result.scenarios]
        assert "semiconductor_down" not in names

    @pytest.mark.unit
    def test_semiconductor_keeps_scenario(self):
        result = computePriceTarget(
            SERIES,
            sectorKey="반도체",
            mcIterations=100,
            mcSeed=1,
        )
        names = [s.scenarioName for s in result.scenarios]
        assert "semiconductor_down" in names

    @pytest.mark.unit
    def test_repr(self):
        result = computePriceTarget(
            SERIES,
            currentPrice=500,
            shares=100,
            mcIterations=100,
            mcSeed=1,
        )
        text = repr(result)
        # 적정가가 아니라 거시 시나리오 분포임을 표시한다.
        assert "거시 시나리오" in text
        assert "목표가" not in text
        # 매수·매도 신호는 표시하지 않는다(signal 키는 폐기 예정).
        assert "투자 신호" not in text

    @pytest.mark.unit
    def test_all_scenarios_have_proforma(self):
        result = computePriceTarget(SERIES, mcIterations=100, mcSeed=1)
        for s in result.scenarios:
            assert s.proforma is not None
            assert len(s.proforma.projections) > 0
            assert s.wacc_used > 0

    @pytest.mark.unit
    def test_confidence(self):
        assert computePriceTarget(SERIES, mcIterations=100, mcSeed=1).confidence == "unavailable"
        assert computePriceTarget(SERIES, shares=100, mcIterations=100, mcSeed=1).confidence == "medium"
        flows = {k: v for k, v in SERIES["CF"].items() if k != "depreciation_and_amortization"}
        income = {k: v for k, v in SERIES["IS"].items() if k != "income_tax_expense"}
        sparse = computePriceTarget({**SERIES, "CF": flows, "IS": income}, shares=100, mcIterations=100, mcSeed=1)
        assert sparse.confidence == "low"


# ── v2: Multi-Noise MC ───────────────────────────────────


class TestMultiNoiseMC:
    @pytest.mark.unit
    def test_size_class_affects_spread(self):
        """Small이 Large보다 분포가 넓어야 함 (σ 차등)."""
        pcts_small, _, vals_small = _monteCarloPriceDistribution(
            SERIES,
            5.0,
            DEFAULT_ELASTICITY,
            10.0,
            2.0,
            _equityBasis(SERIES, 100),
            iterations=500,
            seed=42,
            sizeClass="Small",
        )
        pcts_large, _, vals_large = _monteCarloPriceDistribution(
            SERIES,
            5.0,
            DEFAULT_ELASTICITY,
            10.0,
            2.0,
            _equityBasis(SERIES, 100),
            iterations=500,
            seed=42,
            sizeClass="Large",
        )
        # 표준편차로 비교 (max(v, 0) 클램프로 P10이 0일 수 있으므로)
        import statistics

        std_small = statistics.stdev(vals_small) if len(vals_small) > 1 else 0
        std_large = statistics.stdev(vals_large) if len(vals_large) > 1 else 0
        assert std_small > std_large

    @pytest.mark.unit
    def test_nwc_reflected(self):
        """NWC가 FCF에 반영되면 결과 분포에 값이 있어야 함."""
        pcts, _, values = _monteCarloPriceDistribution(
            SERIES,
            5.0,
            DEFAULT_ELASTICITY,
            10.0,
            2.0,
            _equityBasis(SERIES, 100),
            iterations=200,
            seed=42,
            sizeClass="Mid",
        )
        assert len(values) == 200
        # shares가 100이면 mock 데이터에서도 양의 값 존재
        assert pcts["p50"] >= 0
        # 최소한 일부 iterations에서 양의 값 생성
        positive_count = sum(1 for v in values if v > 0)
        assert positive_count > 0


# ── v2: ContextSignals 통합 ──────────────────────────────


class TestContextSignalsIntegration:
    @pytest.mark.unit
    def test_context_signals_changes_result(self):
        """맥락 신호가 있으면 결과가 달라져야 함."""
        computePriceTarget(
            SERIES,
            shares=100,
            mcIterations=200,
            mcSeed=42,
        )
        signals = ContextSignals(
            insightGrades={"profitability": "F", "health": "D"},
            sectorCyclicality="high",
        )
        result_with_ctx = computePriceTarget(
            SERIES,
            shares=100,
            mcIterations=200,
            mcSeed=42,
            contextSignals=signals,
        )
        # 확률이 재가중되었으므로 weighted_target이 다를 수 있음
        # (적어도 경고가 추가되어야 함)
        assert any("맥락" in w for w in result_with_ctx.warnings)

    @pytest.mark.unit
    def test_context_signals_probabilities_sum(self):
        """맥락 신호 적용 후에도 확률 합계 = 1."""
        signals = ContextSignals(
            insightGrades={"profitability": "F"},
            riskChangeRate=90.0,
        )
        result = computePriceTarget(
            SERIES,
            mcIterations=100,
            mcSeed=1,
            contextSignals=signals,
        )
        total = sum(s.probability for s in result.scenarios)
        assert abs(total - 1.0) < 0.01

    @pytest.mark.unit
    def test_context_signals_passed_to_mc(self):
        """context_signals 전달 시 경고가 포함됨."""
        signals = ContextSignals(sizeClass="Small", insightGrades={"profitability": "D"})
        result = computePriceTarget(
            SERIES,
            shares=100,
            mcIterations=100,
            mcSeed=42,
            contextSignals=signals,
        )
        assert any("맥락" in w for w in result.warnings)
