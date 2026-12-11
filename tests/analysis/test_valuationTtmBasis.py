"""가치평가 입력의 최신 값이 최근 4분기 합(TTM)인지 확인한다.

연간 시계열의 마지막 열이 "2026Q3" 처럼 결산 전 연도이면 손익과 현금흐름은 1~3분기
누적이다. 예전에는 그 9개월치를 한 해 값처럼 읽었고, getTTM 이 연간 시계열의 4년치를
더해 순이익을 4배 가까이 부풀리기도 했다.
"""

from __future__ import annotations

from dartlab.analysis.financial._valuationInputs import _buildValuationSeries
from dartlab.core.utils.extract import AnnualSeries, getTTM


class _Company:
    """연간 시계열과 분기 시계열을 돌려주는 최소 회사."""

    def __init__(self, annual: tuple, quarterly: tuple | None) -> None:
        self._annual = annual
        self._quarterly = quarterly
        self._cache: dict[str, object] = {}

    def _buildFinanceSeries(self, *, freq: str):
        return self._annual if freq == "Y" else self._quarterly


def _annual() -> tuple[dict, list[str]]:
    """2024, 2025 결산과 2026 1~3분기 누적."""

    return (
        {
            "IS": {"sales": [100.0, 120.0, 99.0], "net_profit": [10.0, 12.0, 9.0]},
            "CF": {"operating_cashflow": [15.0, 16.0, 12.0]},
            "BS": {"total_assets": [500.0, 520.0, 540.0]},
        },
        ["2024", "2025", "2026Q3"],
    )


def _quarterly(lastPeriod: str = "2026-Q3") -> tuple[dict, list[str]]:
    """2025-Q4 ~ 2026-Q3 단독 분기."""

    return (
        {
            "IS": {"sales": [30.0, 31.0, 33.0, 35.0], "net_profit": [3.0, 3.0, 3.0, 3.0]},
            "CF": {"operating_cashflow": [4.0, 4.0, 4.0, 4.0]},
            "BS": {"total_assets": [520.0, 525.0, 530.0, 540.0]},
        },
        ["2025-Q4", "2026-Q1", "2026-Q2", lastPeriod],
    )


def testAnnualSeriesTtmIsTheLatestValue() -> None:
    """연간 시계열의 TTM 은 마지막 한 해 값이다. 4년치 합이 아니다."""

    series = AnnualSeries({"IS": {"net_profit": [10.0, 11.0, 12.0, 13.0]}})

    assert getTTM(series, "IS", "net_profit") == 13.0


def testQuarterlySeriesTtmStillSumsFourQuarters() -> None:
    """표식이 없는 분기 시계열은 예전처럼 최근 4분기를 더한다."""

    assert getTTM({"IS": {"net_profit": [1.0, 2.0, 3.0, 4.0]}}, "IS", "net_profit") == 10.0


def testPartialYearFlowsAreReplacedWithTtm() -> None:
    """결산 전 연도 열의 손익과 현금흐름은 최근 4분기 합, 재무상태표는 분기 말 값이다."""

    series, basis = _buildValuationSeries(_Company(_annual(), _quarterly()))

    assert isinstance(series, AnnualSeries)
    assert series["IS"]["sales"][-1] == 129.0
    assert series["IS"]["net_profit"][-1] == 12.0
    assert series["CF"]["operating_cashflow"][-1] == 16.0
    assert series["BS"]["total_assets"][-1] == 540.0
    assert series["IS"]["sales"][:2] == [100.0, 120.0]
    assert basis == {"basePeriod": "2026Q3", "basis": "ttm", "label": "2026Q3 TTM"}


def testMissingQuartersFallBackToLastFiscalYear() -> None:
    """최근 4분기를 맞출 수 없으면 9개월 누적을 쓰지 않고 직전 결산 연도로 간다."""

    series, basis = _buildValuationSeries(_Company(_annual(), _quarterly(lastPeriod="2026-Q2")))

    assert series["IS"]["net_profit"][-1] is None
    assert getTTM(series, "IS", "net_profit") == 12.0
    assert basis["basis"] == "annual"
    assert basis["basePeriod"] == "2025"
    assert "2026Q3" in basis["reason"]


def testFiscalYearEndNeedsNoReplacement() -> None:
    """마지막 열이 결산 연도이면 그대로 쓴다."""

    annual, periods = _annual()
    series, basis = _buildValuationSeries(_Company((annual, ["2023", "2024", "2025"]), None))

    assert series["IS"]["net_profit"][-1] == 9.0
    assert basis == {"basePeriod": "2025", "basis": "annual"}
