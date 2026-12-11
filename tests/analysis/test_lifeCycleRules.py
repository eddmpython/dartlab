"""생애주기 규칙의 경계와 설명 문장을 확인한다.

예전 규칙은 성장률이 highGrowth 상한을 넘는 흑자 회사를 어느 단계에도 넣지 못해
matureStable(신뢰도 0.4)로 보냈고, 이력 3년 안의 적자 1번만으로 turnaround를 붙였다.
설명 문장은 단계별 고정 문장이라 지표와 무관하게 '저성장+고배당'이 나왔다.
"""

from __future__ import annotations

from dartlab.analysis.financial.lifeCycle import (
    UNDETERMINED,
    _classify,
    _marginDirection,
    _ttmPoint,
    _undeterminedReason,
)
from dartlab.story.narrate import narrateLifeCycle

_KR_ADJ = -5.0


def _signals(**kw) -> dict:
    """규칙이 읽는 신호 묶음. 지정하지 않은 값은 흑자 우량 회사 기준."""
    base = {
        "revenueCAGR": 10.0,
        "roicWACCSpread": 4.0,
        "fcfPositiveStreak": 5,
        "dividendPayout": 10.0,
        "operatingMarginSeries": [20.0, 20.0, 20.0],
        "revenueYoySeries": [10.0, 10.0, 10.0],
    }
    base.update(kw)
    return base


def testFastGrowingProfitableCompanyIsHighGrowth() -> None:
    """성장률 33% 흑자 회사는 고성장이다. 상한에 걸려 판정 보류나 성숙안정으로 가지 않는다."""

    phase, confidence, _ = _classify(
        _signals(revenueCAGR=33.0, operatingMarginSeries=[37.0, 40.0, 36.0]), growthAdj=_KR_ADJ
    )

    assert phase == "highGrowth"
    assert confidence == 0.75


def testTwoProfitYearsAfterOneLossIsNotTurnaround() -> None:
    """적자 1번 다음 2년 연속 흑자는 turnaround가 아니다(TTM 유무와 무관)."""

    annualOnly = _signals(revenueCAGR=15.8, operatingMarginSeries=[48.6, 35.5, -23.6])
    withTtm = _signals(revenueCAGR=15.8, operatingMarginSeries=[74.5, 48.6, 35.5, -23.6])

    assert _classify(annualOnly, growthAdj=_KR_ADJ)[0] != "turnaround"
    assert _classify(withTtm, growthAdj=_KR_ADJ)[0] != "turnaround"


def testProfitRightAfterLossIsTurnaround() -> None:
    """바로 앞 기간 적자 다음 최신 값이 흑자이면 turnaround다."""

    phase, _, _ = _classify(_signals(operatingMarginSeries=[5.0, -3.0, -8.0]), growthAdj=_KR_ADJ)

    assert phase == "turnaround"


def testNoMatchingRuleIsUndetermined() -> None:
    """어느 규칙에도 걸리지 않으면 성숙안정을 지어내지 않고 판정 보류(신뢰도 0)를 낸다."""

    signals = _signals(revenueCAGR=None, operatingMarginSeries=[30.8, 92.2])
    phase, confidence, _ = _classify(signals, growthAdj=_KR_ADJ)

    assert phase == UNDETERMINED
    assert confidence == 0.0
    assert "매출 성장률" in _undeterminedReason(signals)


def testMarginDirectionUsesRecentWindow() -> None:
    """마진 방향은 최신 값과 그 앞 3기간 평균으로 본다. 9년 전 높은 마진이 섞이지 않는다."""

    margins = [10.0, 2.0, 3.0, 4.0, 30.0, 30.0, 30.0]

    assert _marginDirection(margins) == "expanding"
    assert _marginDirection([2.0, 10.0, 12.0, 11.0]) == "contracting"


def testNarrationUsesActualIndicators() -> None:
    """설명 문장에는 판정에 쓴 실제 숫자가 들어가고 단계별 고정 문장은 없다."""

    text = narrateLifeCycle(
        {
            "phase": "matureStable",
            "phaseConfidence": 0.85,
            "signals": _signals(
                revenueCAGR=4.2,
                dividendPayout=36.6,
                operatingMarginSeries=[46.1, 13.1, 10.9, 2.5],
                revenueYoySeries=[88.4, 10.9],
                marginDirection="expanding",
                latestPeriod="2026Q3 TTM",
            ),
            "inflection": {"towards": None, "score": 0.0},
        }
    )

    assert text is not None
    assert "4.2%" in text
    assert "2026Q3 TTM 46.1%" in text
    assert "확대" in text
    assert "37%" in text
    assert "저성장" not in text


class _Company:
    """연간 시계열은 2026Q3 누적, 분기 시계열은 단독 분기 8개를 돌려주는 최소 회사."""

    def __init__(self, quarterlySales: list, quarterlyOp: list) -> None:
        self._cache: dict[str, object] = {}
        self._annual = (
            {"IS": {"sales": [100.0, 120.0, 99.0], "operating_profit": [10.0, 12.0, 9.0]}},
            ["2024", "2025", "2026Q3"],
        )
        periods = ["2024-Q4", "2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3"]
        self._quarterly = ({"IS": {"sales": quarterlySales, "operating_profit": quarterlyOp}}, periods)

    def _buildFinanceSeries(self, *, freq: str):
        return self._annual if freq == "Y" else self._quarterly


def testTtmPointComparesFourQuartersWithPreviousFour() -> None:
    """TTM 영업이익률은 최근 4분기 합, 매출 증가율은 그 앞 4분기 합과 비교한 값이다."""

    company = _Company([25.0] * 4 + [30.0, 31.0, 33.0, 36.0], [2.0] * 4 + [3.0, 3.0, 4.0, 3.0])

    point = _ttmPoint(company)

    assert point == {"label": "2026Q3 TTM", "operatingMargin": 10.0, "revenueYoy": 30.0}
