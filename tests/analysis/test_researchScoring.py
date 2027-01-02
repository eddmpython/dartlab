"""투자 점수의 ROE 와 배당, 소유자 이익 계산 계약. 지배주주 금액이 있으면 지배주주 금액을 사용한다."""

from __future__ import annotations

import pytest

from dartlab.analysis.financial.research._scoringValuation import (
    calcAllScores,
    calcBuffettOwnerEarnings,
    calcDuPont,
    calcLynchFairValue,
    calcQmj,
)

pytestmark = pytest.mark.unit

_YEARS = ["2023", "2024", "2025"]


def _series() -> dict:
    """순이익의 80%와 자본의 50%가 지배주주 몫인 회사. 2025년 지배주주 ROE 는 16%, 전체 기준은 10%다."""
    return {
        "IS": {
            "sales": [1_000.0, 1_100.0, 1_210.0],
            "gross_profit": [400.0, 440.0, 484.0],
            "operating_profit": [100.0, 110.0, 125.0],
            "income_before_tax": [100.0, 110.0, 125.0],
            "net_profit": [64.0, 80.0, 100.0],
            "profit_attributable_to_owners_of_parent": [51.2, 64.0, 80.0],
        },
        "BS": {
            "total_assets": [1_800.0, 1_900.0, 2_000.0],
            "total_liabilities": [900.0, 950.0, 1_000.0],
            "total_stockholders_equity": [900.0, 950.0, 1_000.0],
            "owners_of_parent_equity": [450.0, 475.0, 500.0],
            "current_assets": [600.0, 600.0, 600.0],
            "current_liabilities": [300.0, 300.0, 300.0],
            "cash_and_cash_equivalents": [100.0, 100.0, 100.0],
        },
        "CF": {
            "operating_cashflow": [120.0, 130.0, 200.0],
            "purchase_of_property_plant_and_equipment": [-50.0, -60.0, -100.0],
            "dividends_paid": [-10.0, -20.0, -30.0],
        },
    }


def test_duPontUsesOwnersShare() -> None:
    result = calcDuPont(_series(), _YEARS)
    assert result.roe[-1] == pytest.approx(0.16)
    assert result.netMargin[-1] * result.assetTurnover[-1] * result.equityMultiplier[-1] == pytest.approx(0.1, rel=0.05)


def test_qmjPillars() -> None:
    score = calcQmj(_series(), _YEARS)
    assert score.profitability == pytest.approx((0.16 + 0.05 + 0.4 + 0.1) / 4, abs=0.01)
    assert score.growth == pytest.approx(0.1, abs=0.005)
    assert score.safety == pytest.approx((0.5 + 1.0) / 2, abs=0.01)
    assert score.payout == pytest.approx(0.3, abs=0.005)


def test_ownerEarningsSubtractMaintenanceInvestment() -> None:
    assert calcBuffettOwnerEarnings(_series()) == pytest.approx(200.0 - 100.0 * 0.7)
    assert calcBuffettOwnerEarnings({"IS": {"net_profit": [1.0]}}) is None


def test_lynchValueIsGrowthTimesEarningsPerShare() -> None:
    value = calcLynchFairValue(_series(), currentPrice=100.0, sharesOutstanding=10.0)
    assert value.earningsGrowthRate == pytest.approx(25.0, abs=0.01)
    assert value.fairValue == pytest.approx(250.0, abs=0.1)
    assert value.signal == "undervalued"
    assert calcLynchFairValue(_series()).fairValue is None


def test_allScoresShareTheSameReturnOnEquity() -> None:
    scores = calcAllScores(_series(), _YEARS, currentPrice=100.0, sharesOutstanding=10.0)
    assert scores.dupont.roe == calcDuPont(_series(), _YEARS).roe
    assert scores.qmj == calcQmj(_series(), _YEARS)
