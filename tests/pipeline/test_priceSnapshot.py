"""시세 요약 행과 발행 전 검사. 2026-12 발행본에서 확인한 오류를 값으로 재현한다."""

from datetime import date

import pytest

from dartlab.pipeline.priceSnapshot import checkSnapshot, snapshotRow, staleWeekdays

pytestmark = pytest.mark.unit


def _row(price, low, high, asOf="20261230"):
    return {"currentPrice": price, "week52Low": low, "week52High": high, "priceUpdated": asOf}


def testRowKeepsPriceInsideRangeOnDaysWithoutTrades():
    """거래정지 종목은 고가와 저가가 0이다(국내 690종목의 52주 저가가 0원으로 발행됐다)."""
    closes = [1000.0] * 250 + [900.0, 1200.0]
    row = snapshotRow(closes, [1010.0] * 250 + [0, 0], [990.0] * 250 + [0, 0], [10] * 252, lastDate="20261230")
    assert (row["week52Low"], row["currentPrice"], row["week52High"]) == (990.0, 1200.0, 1200.0)


def testRowReturnsAndVolatilityNeedEnoughHistory():
    closes = [100.0 + i for i in range(253)]
    row = snapshotRow(closes, closes, closes, [5] * 253, lastDate="20261230", marketCap=7.0)
    assert row["return1m"] == round((352 / 331 - 1) * 100, 2)
    assert row["return1y"] == 252.0
    assert row["volatility1y"] is not None and row["marketCap"] == 7.0 and row["volumeAvg30d"] == 5
    short = snapshotRow(closes[:30], closes[:30], closes[:30], [5] * 30, lastDate="20261230")
    assert short["return1m"] is not None and short["return3m"] is None and short["volatility1y"] is None


def testStaleWeekdaysCountsOnlyMissingWeekdays():
    assert staleWeekdays("20261204", date(2027, 1, 1)) == 19
    assert staleWeekdays("20261230", date(2026, 12, 31)) == 0
    assert staleWeekdays("20251002", date(2025, 10, 13)) == 6  # 추석 연휴 뒤 첫 발행 전


def testCheckBlocksKoreanSnapshotThatStopped():
    """12월 4일 종가에 멈춘 국내 발행본."""
    rows = {"000660": _row(1253000, 501000, 2987000, "20261204"), "005930": _row(188800, 97800, 374500, "20261204")}
    assert checkSnapshot(rows, today=date(2027, 1, 1)) == ["기준일 20261204 이후 평일 19일의 자료가 없습니다"]
    assert checkSnapshot(rows, today=date(2026, 12, 8)) == []


def testCheckBlocksPriceOutsideItsOwnRange():
    """현재가만 12월이고 52주 고저는 6월인 미국 발행본."""
    rows = {"AAPL": _row(339.98, 35.5, 317.4), "NVDA": _row(136.67, 151.49, 236.54), "KO": _row(93.24, 61, 95.64)}
    assert checkSnapshot(rows, today=date(2026, 12, 31)) == ["현재가가 52주 범위 밖인 종목이 2개입니다(AAPL, NVDA)"]


def testCheckBlocksShrinkingAndMostlyOldSnapshots():
    rows = {str(i): _row(10, 9, 11, "20261230" if i == 0 else "20261201") for i in range(80)}
    previous = {str(i): _row(10, 9, 11, "20261130") for i in range(100)}
    assert checkSnapshot(rows, today=date(2026, 12, 31), previous=previous) == [
        "기준일 20261201 이후 평일 21일의 자료가 없습니다",
        "기준일에 가격이 있는 종목이 직전 발행본 100개에서 79개로 줄었습니다",
    ]
    assert checkSnapshot({}, today=date(2026, 12, 31)) == ["종목이 없습니다"]
