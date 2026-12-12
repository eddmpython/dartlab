"""지배주주 기준 가치평가 입력 계약.

연결 순이익과 자본총계에는 비지배지분 몫이 들어 있다. 주당 가치(RIM, PER, PBR, DCF 지분가치)는
지배주주 순이익과 지배주주 자본으로 계산해야 한다. 자회사 지분율이 낮은 회사는 연결 기준으로
계산하면 주당 가치가 부풀어 오른다.
"""

from __future__ import annotations

import pytest

from dartlab.analysis.valuation._parentBasis import (
    PARENT_PROFIT,
    fillParentProfit,
    nciLatest,
    parentEquityLatest,
    parentEquityValues,
    parentProfitLatest,
    parentProfitRow,
    parentProfitValues,
)
from dartlab.analysis.valuation.residualIncome import calcResidualIncome
from dartlab.core.utils.extract import AnnualSeries

pytestmark = pytest.mark.unit

_SPLIT_A = "net_incomenet_loss_for_the_year_attributable_toowners_of_parent_equity"
_SPLIT_B = "net_profitowners_of_parent_equity"


def _withNci() -> AnnualSeries:
    """자본총계의 60%가 지배주주 몫인 회사. 연결 순이익 100, 지배주주 순이익 60."""
    return AnnualSeries(
        {
            "IS": {
                "net_profit": [100.0, 100.0, 100.0, 100.0],
                PARENT_PROFIT: [60.0, 60.0, 60.0, 60.0],
            },
            "BS": {
                "total_stockholders_equity": [1000.0, 1000.0, 1000.0, 1000.0],
                "owners_of_parent_equity": [600.0, 600.0, 600.0, 600.0],
                "noncontrolling_interests_equity": [400.0, 400.0, 400.0, 400.0],
            },
        }
    )


def _withoutParentRows() -> AnnualSeries:
    """지배주주 자본 행이 없는 회사(별도 재무제표만 있는 회사)."""
    return AnnualSeries(
        {
            "IS": {"net_profit": [100.0, 110.0, 120.0, 130.0]},
            "BS": {"total_stockholders_equity": [1000.0, 1050.0, 1100.0, 1150.0]},
        }
    )


def testSplitNamesMergePerColumn():
    """사업보고서와 분기보고서의 이름이 갈라진 지배주주 순이익을 열마다 한 행으로 모은다."""
    rows = {
        _SPLIT_A: [10.0, None, None, 40.0],
        _SPLIT_B: [None, 20.0, None, None],
        "profit_from_continuing_operations_attributable_to_owners_of_parent": [None, None, 25.0, None],
        "profit_from_discontinued_operations_attributable_to_owners_of_parent": [None, None, 5.0, None],
    }
    assert parentProfitRow(rows) == [10.0, 20.0, 30.0, 40.0]


def testNetMinusNciFillsEmptyColumn():
    rows = {
        PARENT_PROFIT: [60.0, None],
        "net_profit": [100.0, 90.0],
        "profit_attributable_to_noncontrolling_interests": [40.0, 35.0],
    }
    assert parentProfitRow(rows) == [60.0, 55.0]


def testNoParentRowGivesNone():
    assert parentProfitRow({"net_profit": [1.0, 2.0]}) is None
    assert parentProfitRow({}) is None


def testFillParentProfitWritesCanonicalRow():
    series = {"IS": {_SPLIT_A: [1.0, None], _SPLIT_B: [None, 2.0]}}
    fillParentProfit(series)
    assert series["IS"][PARENT_PROFIT] == [1.0, 2.0]


def testQuarterSumAfterFillUsesBothNames():
    """분기마다 이름이 다른 행을 모은 다음에야 최근 4분기 합이 나온다."""
    quarterly = {"IS": {_SPLIT_A: [10.0, None, None, 13.0], _SPLIT_B: [None, 11.0, 12.0, None]}}
    fillParentProfit(quarterly)
    assert sum(quarterly["IS"][PARENT_PROFIT]) == 46.0


def testParentEquityUsesParentRowWhenPresent():
    series = _withNci()
    assert parentEquityValues(series) == [600.0, 600.0, 600.0, 600.0]
    assert parentEquityLatest(series) == 600.0
    assert nciLatest(series) == 400.0


def testWithoutParentEquityFallsBackToConsolidated():
    series = _withoutParentRows()
    assert parentEquityValues(series) == [1000.0, 1050.0, 1100.0, 1150.0]
    assert parentProfitValues(series) == [100.0, 110.0, 120.0, 130.0]
    assert nciLatest(series) == 0.0


def testEmptyParentProfitIsEstimatedWithWarning():
    series = _withNci()
    series["IS"][PARENT_PROFIT] = [60.0, 60.0, None, 60.0]
    warnings: list[str] = []
    values = parentProfitValues(series, warnings)
    assert values[2] == pytest.approx(60.0)
    assert len(warnings) == 1


def testNetProfitSplitAcrossNamesIsReadPerColumn():
    """순이익이 분기마다 net_profit 과 net_income 으로 갈라져도 열마다 읽어 추정한다(현대자동차)."""
    series = {
        "IS": {"net_profit": [100.0, None, 100.0, 100.0], "net_income": [None, 80.0, None, None]},
        "BS": {
            "total_stockholders_equity": [1000.0] * 4,
            "owners_of_parent_equity": [900.0] * 4,
            "noncontrolling_interests_equity": [100.0] * 4,
        },
    }
    assert parentProfitValues(series) == pytest.approx([90.0, 72.0, 90.0, 90.0])


def testLatestFollowsSeriesKind():
    annual = _withNci()
    annual["IS"][PARENT_PROFIT] = [50.0, 55.0, 60.0, 65.0]
    assert parentProfitLatest(annual) == 65.0

    quarterly = {
        "IS": {"net_profit": [30.0] * 5, PARENT_PROFIT: [15.0, 16.0, 17.0, 18.0, None]},
        "BS": {
            "total_stockholders_equity": [1000.0] * 5,
            "owners_of_parent_equity": [500.0] * 5,
        },
    }
    # 마지막 분기가 비면 그 분기는 지배주주 자본 비율로 추정해 4분기 합에 넣는다.
    assert parentProfitLatest(quarterly) == pytest.approx(16.0 + 17.0 + 18.0 + 15.0)


def testResidualIncomeUsesParentBasis():
    """비지배지분이 큰 회사의 RIM 주당 장부가는 지배주주 자본으로 계산한다."""
    result = calcResidualIncome(_withNci(), shares=10, coe=10.0)
    assert result is not None
    assert result.bps == pytest.approx(60.0)
    # 지배주주 ROE 10%, 자본비용 10%라 잔여이익이 0이다. 연결 기준이면 100 - 60 = 40이 남는다.
    assert all(abs(row["ri"]) < 1e-6 for row in result.riHistory)


def testResidualIncomeWithoutNciIsUnchanged():
    result = calcResidualIncome(_withoutParentRows(), shares=10, coe=10.0)
    assert result is not None
    assert result.bps == pytest.approx(115.0)
