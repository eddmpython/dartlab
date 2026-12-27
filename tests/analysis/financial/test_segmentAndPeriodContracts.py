"""부문 추세와 재무 스냅샷의 비교 기간과 결측 처리."""

from types import SimpleNamespace

import pytest

from dartlab.analysis.financial import _revenueSegment
from dartlab.analysis.financial.dataAssets import sliceFinanceSeries

pytestmark = pytest.mark.unit


def testSegmentGrowthAndOperatingMargin(monkeypatch):
    """사업부별로 같은 기간의 영업이익률을 계산하고 전기 매출 0은 증가율을 보류한다."""
    company = SimpleNamespace(_cache={}, stockCode="000001")
    years = ["2024", "2023"]
    sales = {
        "신규": {"2024": 30, "2023": 0},
        "중단": {"2024": 0, "2023": 0},
        "기존": {"2024": 120, "2023": 100},
    }
    income = {"기존": {"2024": 18, "2023": 10}, "신규": {"2024": -3, "2023": -1}}

    def _revenue(target, *, basePeriod):
        assert target is company and basePeriod == "2024"
        return sales, years

    def _income(target, periods):
        assert target is company and periods == years
        return income

    monkeypatch.setattr(_revenueSegment, "_selectDocsRevenue", _revenue)
    monkeypatch.setattr(_revenueSegment, "_selectDocsOpIncome", _income)
    result = _revenueSegment.calcSegmentTrend(company, basePeriod="2024")
    assert result["yearCols"] == years
    existing, new = result["rows"]
    assert existing["name"] == "기존" and existing["yoy"] == pytest.approx(20)
    assert existing["opMargins"] == {"2024": 15, "2023": 10}
    assert existing["opMarginDirection"] == "개선"
    assert new["name"] == "신규" and new["yoy"] is None
    assert new["opMargins"] == {"2024": -10}
    assert new["opMarginDirection"] is None


def testFinanceSliceKeepsObservedOrderAndDistinguishesRequestedPeriod():
    """비어 있는 기준 분기를 앞 분기로 대체해도 요청일, 최종 관측일을 따로 기록한다."""
    series = {"IS": {"sales": [400, 100, 200], "profit": [40, 10]}}
    periods = ["2025Q4", "2025-Q1", "2025Q2"]
    result, effective, latest, requested = sliceFinanceSeries(series, periods, "2025-Q3")
    assert result == {"IS": {"sales": [100, 200], "profit": [10, None]}}
    assert (effective, latest, requested) == ("2025-Q2", "2025-Q4", "2025-Q3")
    assert sliceFinanceSeries(series, periods, "2025")[0]["IS"]["sales"] == [400, 100, 200]
    assert series["IS"]["profit"] == [40, 10]


@pytest.mark.parametrize("period", ["2024-Q4", "2026-Q1", "2025-Q5", "2025-05-10"])
def testFinanceSliceRejectsInvalidOrOutOfRangePeriods(period):
    with pytest.raises(ValueError):
        sliceFinanceSeries({"BS": {"assets": [10, 15]}}, ["2025Q1", "2025Q4"], period)
