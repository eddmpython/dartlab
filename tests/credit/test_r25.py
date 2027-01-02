"""신용 엔진의 평가 기간. 최신 분기말 잔액과 그 분기까지 12개월 손익으로 평가한다."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.credit.engine import evaluateCompany
from dartlab.credit.scoring.metrics import calcAllMetrics, calcSeparateMetrics
from tests.conftest import _MockSelectResult

pytestmark = pytest.mark.unit

_QUARTERS = [f"{year}Q{quarter}" for year in range(2023, 2027) for quarter in (1, 2, 3, 4)][:-1]
_BALANCES = {"자산총계": 1000.0, "부채총계": 300.0, "자본총계": 700.0, "유동자산": 400.0, "유동부채": 200.0}


def _frame(accounts: dict[str, list[float | None]]) -> pl.DataFrame:
    return pl.DataFrame(
        [{"항목": name, **dict(zip(_QUARTERS, values, strict=True))} for name, values in accounts.items()]
    )


class _QuarterlyCompany:
    stockCode, corpName, market, sector = "000000", "분기회사", "KR", None

    def __init__(self, sales: dict[str, float | None] | None = None):
        ramp = [float(i + 1) for i in range(len(_QUARTERS))]
        revenue = [(sales or {}).get(q, v) for q, v in zip(_QUARTERS, ramp, strict=True)]
        profit = [None if v is None else v / 10 for v in revenue]
        self._statements = {
            "BS": _frame({name: [value + i for i in range(len(_QUARTERS))] for name, value in _BALANCES.items()}),
            "IS": _frame({"매출액": revenue, "영업이익": profit, "당기순이익": profit}),
            "CF": _frame({"영업활동현금흐름": profit, "유형자산의취득": [0.1] * len(_QUARTERS)}),
        }

    def select(self, statement, accounts, *, strict=True):
        return _MockSelectResult(self._statements[statement].filter(pl.col("항목").is_in(accounts)), statement)


def test_latestRowUsesTwelveMonthsAndLatestBalance():
    metrics = calcAllMetrics(_QuarterlyCompany())
    latest, previous = metrics["history"][:2]
    assert (latest["period"], previous["period"]) == ("2026Q3", "2025")
    assert latest["revenue"] == 12 + 13 + 14 + 15
    assert latest["totalAssets"] == 1000 + _QUARTERS.index("2026Q3")
    assert previous["revenue"] == 9 + 10 + 11 + 12
    assert metrics["businessStability"]["latestRevenue"] == latest["revenue"]
    assert evaluateCompany(_QuarterlyCompany())["latestPeriod"] == "2026Q3"


def test_confirmedAmountsReplaceStatementRows():
    company = _QuarterlyCompany()
    amounts = {"revenue": 60.0, "operatingIncome": 6.0, "netIncome": 5.0, "operatingCashflow": None}
    balances = {
        "assets": 900.0,
        "liabilities": 200.0,
        "equity": 400.0,
        "currentAssets": 30.0,
        "currentLiabilities": 10.0,
    }
    company._reportedAmounts = lambda scope: {
        "2026Q3": amounts | balances,
        "2025Q4": amounts | balances | {"revenue": 41.0},
    }
    latest, previous, older = calcAllMetrics(company)["history"][:3]
    assert (latest["revenue"], latest["operatingIncome"], latest["ocf"]) == (60.0, 6.0, None)
    assert (latest["totalAssets"], latest["debtRatio"], latest["currentRatio"]) == (900.0, 50.0, 300.0)
    assert (previous["period"], previous["revenue"]) == ("2025", 41.0)
    assert older["revenue"] == 5 + 6 + 7 + 8


def test_missingQuarterUsesLatestCompleteYear():
    metrics = calcAllMetrics(_QuarterlyCompany({"2026Q2": None}))
    assert metrics["history"][0]["period"] == "2025"
    assert metrics["businessStability"]["latestRevenue"] == 42


def test_separateMetricsUseTwelveMonths():
    class _Parent:
        def _getFinanceBuild(self, period, scope):
            assert (period, scope) == ("q", "OFS")
            series = {
                "BS": {"total_assets": [90.0] * 4 + [100.0], "shortterm_borrowings": [30.0] * 4 + [20.0]},
                "IS": {"operating_profit": [9.0, 1.0, 2.0, 3.0, 4.0]},
                "CF": {},
            }
            return series, ["2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]

    separate = calcSeparateMetrics(_Parent())
    assert (separate["period"], separate["totalAssets"], separate["ebitda"]) == ("2026Q3", 100.0, 10.0)
    assert separate["separateDebtToEbitda"] == 2.0


def test_trendDirectionFollowsTime():
    from dartlab.credit.features.narrative import narrateTrend

    def rows(*ratios):
        periods = ("2026Q3", "2025", "2024", "2023")
        return [{"period": p, "debtToEbitda": ratio} for p, ratio in zip(periods, ratios, strict=True)]

    assert "4개 기간 연속 악화" in narrateTrend(rows(4.0, 3.0, 2.0, 1.0))
    assert "4개 기간 연속 개선" in narrateTrend(rows(1.0, 2.0, 3.0, 4.0))
    assert "2023년 1.0배에서 2025년 6.0배까지 악화 후 2026Q3 1.5배로 회복" in narrateTrend(rows(1.5, 6.0, 2.0, 1.0))


def test_credit_axis_filter_unknown_raises():
    """기존 동작 — 없는 축 ValueError 보호."""
    from dartlab.credit import _filterAxis

    # _filterAxis 는 result + axis 받음
    with pytest.raises(ValueError, match="알 수 없는 신용분석 축"):
        _filterAxis({"grade": "dCR-AA"}, "없는축")


def test_credit_score_meaning_label_present():
    """R22-1: _scoreMeaning 라벨 보호 (회귀)."""
    from dartlab.credit.engine import _CREDIT_SCORE_LEGEND

    assert "위험 점수" in _CREDIT_SCORE_LEGEND
    assert "value" in _CREDIT_SCORE_LEGEND
