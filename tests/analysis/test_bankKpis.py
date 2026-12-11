"""은행 KPI, 발행주식 총수 조회, 금융사 보고서 분기를 확인한다.

금융사는 영업이익률, 부채비율, ROIC 로 평가하면 값이 뜻을 잃는다. 보고서는 그 블록 대신
ROE, PBR, 대출채권 대비 순이자이익률, 대손비용률 블록을 싣는다.
"""

from __future__ import annotations

import polars as pl
import pytest

pytestmark = pytest.mark.unit


class _QuarterCompany:
    """분기 시계열만 가진 회사."""

    def __init__(self, series: dict, periods: list[str]):
        self._series = series
        self._periods = periods

    def _buildFinanceSeries(self, freq: str = "Q"):
        if freq == "Q":
            return self._series, self._periods
        return None


def _bankSeries() -> tuple[dict, list[str]]:
    """6개 분기. 순이자이익은 앞 3개 분기가 net_interest_expenses 이름에만 있다."""
    periods = ["2025-Q2", "2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3"]
    series = {
        "IS": {
            "net_interest_expenses": [100.0, 100.0, 100.0, None, None, None],
            "net_interest_income": [None, None, None, 110.0, 120.0, 130.0],
            "expenses_of_allowance_for_doubtful_accounts": [10.0, 10.0, 10.0, 10.0, 10.0, 10.0],
            "net_profit": [50.0, 50.0, 50.0, 50.0, 50.0, 50.0],
        },
        "BS": {
            "loans": [10_000.0] * 6,
            "total_stockholders_equity": [2_000.0] * 6,
        },
    }
    return series, periods


def testNetInterestMergesTwoAccountNamesPerQuarter() -> None:
    """같은 순이자이익이 분기에 따라 다른 계정 이름에 담겨도 4개 분기 합을 낸다."""
    from dartlab.analysis.financial.sectorKpi.bank import calcBankKpis

    series, periods = _bankSeries()
    result = calcBankKpis(_QuarterCompany(series, periods), basePeriod="2026-Q3")

    assert result["period"] == "2026-Q3"
    assert result["netInterest"]["niiTTM"] == pytest.approx(100.0 + 110.0 + 120.0 + 130.0)
    assert result["netInterest"]["latest"] == pytest.approx(4.6)
    assert result["roePbr"]["roe"] == pytest.approx(10.0)
    assert result["creditCost"]["basis"] == "ttm"
    assert result["creditCost"]["latest"] == pytest.approx(0.4)


def testBasePeriodDropsLaterQuartersAndSkipsPbr() -> None:
    """기준 분기 뒤의 분기는 쓰지 않고, 과거 기준이면 현재 주가로 PBR 을 만들지 않는다."""
    from dartlab.analysis.financial.sectorKpi.bank import calcBankKpis

    series, periods = _bankSeries()
    result = calcBankKpis(_QuarterCompany(series, periods), basePeriod="2026-Q1")

    assert result["period"] == "2026-Q1"
    assert result["netInterest"]["niiTTM"] == pytest.approx(100.0 * 3 + 110.0)
    assert "pbr" not in result["roePbr"]


class _StockReport:
    def __init__(self, frame: pl.DataFrame):
        self._frame = frame

    def extract(self, _topic):
        return self._frame


def testSharesAcceptVotingCommonLabelAndSkipEmptyLatestRow() -> None:
    """'의결권 있는 보통주' 표기를 받고, 값이 빈 최근 분기 대신 값이 있는 분기를 쓴다.

    신한지주와 기업은행은 구분 칸을 '의결권 있는 보통주'로 적고 3분기 보고서의 주식총수 표를
    비워 둔다. 예전 조회는 '보통주' 와 정확히 같은 줄의 가장 최근 값만 읽어 None 이었다.
    """
    from dartlab.analysis.financial._companyLookup import _getSharesOutstandingInput

    frame = pl.DataFrame(
        {
            "se": ["합계", "의결권 있는\n보통주", "의결권 없는 우선주", "의결권 있는 보통주"],
            "stlm_dt": ["2026-09-30", "2026-06-30", "2026-06-30", "2026-09-30"],
            "istc_totqy": [None, 474_654_361.0, None, None],
        }
    )
    company = type("Company", (), {"_report": _StockReport(frame)})()

    resolved = _getSharesOutstandingInput(company)

    assert resolved == {"value": 474_654_361, "period": "2026-06-30", "source": "report.stockTotal"}


def testSharesReadCommaSeparatedText() -> None:
    """수량이 쉼표가 든 글자로 와도 읽는다."""
    from dartlab.analysis.financial._companyLookup import _getSharesOutstandingInput

    frame = pl.DataFrame({"se": ["보통주"], "stlm_dt": ["2026-06-30"], "istc_totqy": ["354,687,734"]})
    company = type("Company", (), {"_report": _StockReport(frame)})()

    assert _getSharesOutstandingInput(company)["value"] == 354_687_734


def testFinancialReportSwapsGeneralBlocksForFinancialKpi() -> None:
    """금융사는 영업이익률, ROIC, 부채비율 블록 대신 financialKpi 를 만든다. 일반 기업은 반대다."""
    from dartlab.story.registry import _makeNeed

    financial = _makeNeed(None, financial=True)
    general = _makeNeed(None, financial=False)

    for key in ("marginTrend", "roicTimeline", "leverageTrend", "coverageTrend", "sectorKpi"):
        assert financial(key) is False
        assert general(key) is True
    assert financial("financialKpi") is True
    assert general("financialKpi") is False
    assert financial("returnTrend") is True


def testFinancialKpiBlockIsInTheCatalog() -> None:
    """financialKpi 는 수익성 섹션의 블록으로 카탈로그에 있다."""
    from dartlab.story.catalog import getBlockMeta

    meta = getBlockMeta("financialKpi")
    assert meta is not None
    assert meta.section == "수익성"
