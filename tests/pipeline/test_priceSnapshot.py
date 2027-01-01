"""시세 요약 행과 발행 전 검사. 2026-12 발행본에서 확인한 오류를 값으로 재현한다."""

from datetime import date, timedelta

import pytest

from dartlab.pipeline.priceSnapshot import checkSnapshot, snapshotRow, staleWeekdays

pytestmark = pytest.mark.unit


def _row(price, low, high, asOf="20261230"):
    return {"currentPrice": price, "week52Low": low, "week52High": high, "priceUpdated": asOf}


def _days(count: int) -> list[str]:
    """2026-12-30 에서 끝나는 평일."""
    days = [date(2026, 12, 30) - timedelta(days=n) for n in range(count * 2)]
    return sorted(day.strftime("%Y%m%d") for day in days if day.weekday() < 5)[-count:]


def testRowKeepsPriceInsideRangeOnDaysWithoutTrades():
    """거래정지 종목은 고가와 저가가 0이다(국내 690종목의 52주 저가가 0원으로 발행됐다)."""
    closes = [1000.0] * 250 + [900.0, 1200.0]
    row = snapshotRow(_days(252), closes, [1010.0] * 250 + [0, 0], [990.0] * 250 + [0, 0], [10] * 252)
    assert (row["week52Low"], row["currentPrice"], row["week52High"]) == (990.0, 1200.0, 1200.0)


def testReturnsAndRangeFollowTheCalendar():
    """SK하이닉스의 2026-12-30 종가. 252거래일 전(2025-12-16)과 비교하면 1년 수익률이 113%, 52주 최저가가 525,000원이 된다."""
    days = ["20251216", "20251230", "20260102", "20260930", "20261130", "20261230"]
    closes = [530.0, 651.0, 677.0, 1768.0, 1237.0, 1129.0]
    row = snapshotRow(days, closes, closes, [525.0, 634.0, 647.0, 1700.0, 1200.0, 1100.0], [1] * 6)
    assert row["return1y"] == round((1129 / 651 - 1) * 100, 2) == 73.43
    assert row["return3m"] == round((1129 / 1768 - 1) * 100, 2)  # 2026-09-30
    assert row["return1m"] == round((1129 / 1237 - 1) * 100, 2)  # 2026-11-30
    assert (row["week52Low"], row["week52High"]) == (647.0, 1768.0)


def testMonthWithoutTheSameDayUsesItsLastDay():
    row = snapshotRow(["20270226", "20270301", "20270331"], [100.0, 200.0, 300.0], [0] * 3, [0] * 3, [1] * 3)
    assert row["return1m"] == 200.0  # 3월 31일의 한 달 전은 2월 28일이고, 그날까지의 마지막 종가는 2월 26일이다


def testRowReturnsAndVolatilityNeedEnoughHistory():
    closes = [100.0 + i for i in range(300)]
    row = snapshotRow(_days(300), closes, closes, closes, [5] * 300, marketCap=7.0)
    assert row["volatility1y"] is not None and row["marketCap"] == 7.0 and row["volumeAvg30d"] == 5
    short = snapshotRow(_days(30), closes[:30], closes[:30], closes[:30], [5] * 30)
    assert short["return1m"] is not None and short["return3m"] is None and short["volatility1y"] is None


def testStaleWeekdaysCountsOnlyMissingWeekdays():
    assert staleWeekdays("20261204", date(2027, 1, 1)) == 19
    assert staleWeekdays("20261230", date(2026, 12, 31)) == 0
    assert staleWeekdays("20251002", date(2025, 10, 13)) == 6  # 추석 연휴 뒤 첫 발행 전


def testCheckBlocksKoreanSnapshotThatStopped():
    """12월 4일 종가에 멈춘 국내 발행본."""
    rows = {"000660": _row(1253000, 501000, 2987000, "20261204"), "005930": _row(188800, 97800, 374500, "20261204")}
    assert checkSnapshot(rows, today=date(2027, 1, 1)) == ["20261204 이후 평일 19일의 자료가 없습니다"]
    assert checkSnapshot(rows, today=date(2026, 12, 8)) == []


def testCheckBlocksStoppedHistoryBehindNewerPrices():
    """현재가만 네이버에서 최신으로 받으면 행의 기준일로는 일별 이력이 멈춘 것을 알 수 없다."""
    rows = {"000660": _row(1129000, 647000, 2987000, "20261230")}
    assert checkSnapshot(rows, today=date(2027, 1, 1), historyEnd="20261229") == []
    assert checkSnapshot(rows, today=date(2027, 1, 1), historyEnd="20261204") == [
        "20261204 이후 평일 19일의 자료가 없습니다"
    ]


def testCheckBlocksPriceOutsideItsOwnRange():
    """현재가만 12월이고 52주 고저는 6월인 미국 발행본."""
    rows = {"AAPL": _row(339.98, 35.5, 317.4), "NVDA": _row(136.67, 151.49, 236.54), "KO": _row(93.24, 61, 95.64)}
    assert checkSnapshot(rows, today=date(2026, 12, 31)) == ["현재가가 52주 범위 밖인 종목이 2개입니다(AAPL, NVDA)"]


def testCheckBlocksShrinkingAndMostlyOldSnapshots():
    days = {0: "20261230", 1: "20261130", 2: "20260102"}  # 네이버가 더 최신인 종목, 하루 늦은 종목, 상장이 끝난 종목
    rows = {str(i): _row(10, 9, 11, days.get(i, "20261201")) for i in range(80)}
    previous = {str(i): _row(10, 9, 11, "20261130") for i in range(100)}
    assert checkSnapshot(rows, today=date(2026, 12, 31), previous=previous) == [
        "20261201 이후 평일 21일의 자료가 없습니다",
        "가격이 있는 종목이 직전 발행본 100개에서 79개로 줄었습니다",
    ]
    assert checkSnapshot({}, today=date(2026, 12, 31)) == ["종목이 없습니다"]
