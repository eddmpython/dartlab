"""분기 말 시가총액으로 계산한 과거 PER·PBR 계약.

비율 패널에는 주가가 들어간 배수가 없어 과거 PER·PBR 범위가 국내 회사에서 늘 비어 있었다. PER은 분기 말
이전 마지막 거래일 시가총액(보통주+우선주)을 그 분기까지 최근 4개 분기 지배주주 순이익으로, PBR은 그 분기
말 지배주주 자본으로 나눈다.
"""

from __future__ import annotations

from datetime import date

import pytest

from dartlab.analysis.financial._multipleHistory import multiplesFromInputs, shareCodes

pytestmark = pytest.mark.unit

_PERIODS = ["2024-Q1", "2024-Q2", "2024-Q3", "2024-Q4", "2025-Q1", "2025-Q2"]
_CAPS = [
    (date(2024, 3, 29), 1000.0),
    (date(2024, 6, 28), 1100.0),
    (date(2024, 9, 30), 1200.0),
    (date(2024, 12, 30), 1300.0),
    (date(2025, 3, 31), 1400.0),
    (date(2025, 6, 30), 1500.0),
    (date(2025, 8, 1), 1600.0),
]


def testPreferredCodesShareTheFirstFiveDigits():
    assert shareCodes("005380") == ["005380", "005385", "005387", "005389", "00538K", "00538L"]
    # 보통주 코드가 0으로 끝나지 않으면 우선주를 찾지 않는다.
    assert shareCodes("00104K") == ["00104K"]


def testDailyMarketCapAddsPreferredAndKeepsCommonTradingDays(monkeypatch):
    """보통주와 우선주 시가총액을 날짜마다 더하고, 보통주가 거래되지 않은 날은 버린다."""
    import polars as pl

    from dartlab.analysis.financial._multipleHistory import dailyMarketCap
    from dartlab.gather.bulkData import hfBulk

    calls = {}

    def _fake(**kwargs):
        calls.update(kwargs)
        return pl.DataFrame(
            {
                "BAS_DD": ["20240102", "20240102", "20240103", "20240104"],
                "ISU_CD": ["005380", "005385", "005385", "005380"],
                "MKTCAP": [1000, 50, 60, 1100],
            }
        )

    monkeypatch.setattr(hfBulk, "loadFiltered", _fake)
    out = dailyMarketCap("005380", date(2024, 1, 1))
    assert out == [(date(2024, 1, 2), 1050.0), (date(2024, 1, 4), 1100.0)]
    assert calls["stockCodes"][:2] == ["005380", "005385"]
    assert calls["adjustment"] == "raw"
    assert calls["start"] == "2024-01-01"

    def _broken(**kwargs):
        raise OSError("offline")

    monkeypatch.setattr(hfBulk, "loadFiltered", _broken)
    assert dailyMarketCap("005380", date(2024, 1, 1)) is None


def testPerUsesLastFourQuartersAndPbrUsesQuarterEndEquity():
    out = multiplesFromInputs(_PERIODS, [10.0, 20.0, 30.0, 40.0, 50.0, 60.0], [500.0] * 6, _CAPS)
    assert out is not None
    # 최근 4개 분기 합이 생기는 2024Q4부터 PER이 있다.
    assert out["per"] == [
        ("2024Q4", pytest.approx(13.0)),
        ("2025Q1", pytest.approx(10.0)),
        ("2025Q2", pytest.approx(1500.0 / 180.0)),
    ]
    assert [p for p, _ in out["pbr"]] == ["2024Q1", "2024Q2", "2024Q3", "2024Q4", "2025Q1", "2025Q2"]
    # 현재 값은 마지막 거래일 시가총액과 마지막 분기 실적이다.
    current = out["current"]
    assert current["date"] == "2025-08-01"
    assert current["period"] == "2025Q2"
    assert current["per"] == pytest.approx(1600.0 / 180.0)
    assert current["pbr"] == pytest.approx(1600.0 / 500.0)


def testLossQuartersAreCountedNotPlotted():
    out = multiplesFromInputs(_PERIODS, [-50.0, -50.0, -50.0, -50.0, 300.0, 100.0], [500.0] * 6, _CAPS)
    assert out["lossQuarters"] == 1
    assert [p for p, _ in out["per"]] == ["2025Q1", "2025Q2"]


def testMissingLatestProfitLeavesCurrentPerEmpty():
    """마지막 분기 실적이 비면 몇 분기 전 실적으로 현재 PER을 만들지 않는다."""
    out = multiplesFromInputs(_PERIODS, [10.0, 20.0, 30.0, 40.0, 50.0, None], [500.0] * 6, _CAPS)
    assert out["current"]["period"] == "2025Q2"
    assert out["current"]["ttmProfit"] is None
    assert out["current"]["per"] is None
    assert out["current"]["pbr"] == pytest.approx(1600.0 / 500.0)


def testQuarterWithoutTradingDayNearItsEndIsSkipped():
    caps = [(d, v) for d, v in _CAPS if d != date(2024, 9, 30)]
    out = multiplesFromInputs(_PERIODS, [10.0] * 6, [500.0] * 6, caps)
    assert "2024Q3" not in [p for p, _ in out["pbr"]]


def testAsOfCutsQuartersAndTradingDays():
    out = multiplesFromInputs(
        _PERIODS, [10.0, 20.0, 30.0, 40.0, 50.0, 60.0], [500.0] * 6, _CAPS, asOf=date(2024, 12, 31)
    )
    assert out["current"]["date"] == "2024-12-30"
    assert out["current"]["period"] == "2024Q4"
    assert out["current"]["per"] == pytest.approx(13.0)
    assert [p for p, _ in out["per"]] == ["2024Q4"]


def testMissingQuarterBreaksTrailingFourQuarterSum():
    """분기가 통째로 빠진 시계열(2024Q4 없음)은 떨어진 분기를 묶어 최근 4개 분기 합을 만들지 않는다."""
    periods = ["2024-Q1", "2024-Q2", "2024-Q3", "2025-Q1", "2025-Q2"]
    caps = [(d, v) for d, v in _CAPS if d != date(2024, 12, 30)]
    out = multiplesFromInputs(periods, [10.0] * 5, [500.0] * 5, caps)
    assert out["per"] == []
    assert out["current"]["ttmProfit"] is None


def testCheapPerWithExpensivePbrIsReportedAsSplit(monkeypatch):
    """이익 정점의 경기민감 회사처럼 PER 은 과거 최저, PBR 은 과거 상단이면 종합을 한쪽으로 덮지 않는다."""
    from dartlab.analysis.financial import _multipleHistory
    from dartlab.analysis.financial.macroExposure import calcValuationBand

    history = {
        "per": [(f"2020Q{i % 4 + 1}", v) for i, v in enumerate([10.0, 11.0, 12.0, 13.0, 14.0, 150.0, 180.0])],
        "pbr": [(f"2020Q{i % 4 + 1}", v) for i, v in enumerate([1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6])],
        "lossQuarters": 0,
        "current": {"date": "2026-12-04", "period": "2026Q3", "ttmProfit": 100.0, "per": 5.0, "pbr": 2.0},
    }
    monkeypatch.setattr(_multipleHistory, "multipleHistory", lambda company, basePeriod=None: history)

    class _Company:
        stockCode = "000000"

    out = calcValuationBand(_Company())
    assert out["bands"]["per"]["zoneLabel"] == "저평가"
    assert out["bands"]["per"]["median"] == 13.0
    assert out["bands"]["pbr"]["zoneLabel"] == "고평가"
    assert out["overallZone"] == "PER·PBR 엇갈림"
