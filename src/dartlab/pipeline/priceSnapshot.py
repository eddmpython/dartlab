"""발행용 시세 요약(``prices-snapshot*.json``)의 행 계산과 발행 전 검사.

국내(``.github/scripts/prebuild/buildPricesSnapshot.py``)와 미국(``pipeline.stages.edgarPrices``)이 함께 쓴다.
현재가, 수익률, 52주 고저, 변동성은 반드시 하나의 일별 이력에서 계산한다. 현재가만 따로 바꾸면 서로 다른
기간의 값이 한 행에 섞인다(2026-12 미국 발행본은 종목의 71%가 자기 52주 범위 밖이었다).
"""

from __future__ import annotations

import calendar
import math
from bisect import bisect_right
from collections import Counter
from datetime import date, datetime, timedelta

# 발행본 기준일과 실행일 사이에 비어도 되는 평일 수. 가장 긴 연휴(2025년 추석은 평일 5일) 뒤에 자료가 하루
# 늦게 발행되는 경우까지 통과시키고, 수집이 멈춘 경우는 걸러낸다.
MAX_STALE_WEEKDAYS = 7
_MIN_COUNT_RATIO = 0.9  # 종목 수가 직전 발행본의 이 비율보다 적으면 발행하지 않는다
# 거래일 수로 정하면 나라마다 기간이 달라진다. 한국은 1년이 약 243거래일이어서 252거래일 전은 1년 2주 전이다.
_RET_MONTHS = {"return1m": 1, "return3m": 3, "return1y": 12}


def staleWeekdays(latest: str, today: date) -> int:
    """마지막 기준일 다음 날부터 실행일 전날까지의 평일 수를 센다.

    Args:
        latest: 마지막 기준일 ``YYYYMMDD``.
        today: 실행일.

    Returns:
        int. 자료가 비어 있는 평일 수(휴장일 포함).

    Raises:
        ValueError: latest 가 날짜가 아니면.

    Example:
        >>> staleWeekdays("20261204", date(2027, 1, 1))
        19
    """
    day = datetime.strptime(latest, "%Y%m%d").date()
    return sum((day + timedelta(days=n)).weekday() < 5 for n in range(1, (today - day).days))


def _monthsBefore(day: date, months: int) -> str:
    """``months`` 개월 전 같은 날 ``YYYYMMDD``. 그 달에 없는 날이면 말일이다."""
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1])).strftime("%Y%m%d")


def _volatility1y(closes: list) -> float | None:
    """최근 1년 종가의 일별 로그수익률 표본표준편차 × √252 × 100 (최소 60개)."""
    window = [c for c in closes if c > 0]
    rets = [math.log(now / before) for before, now in zip(window, window[1:])]
    if len(rets) < 60:
        return None
    mean = sum(rets) / len(rets)
    return round(math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(252) * 100, 2)


def snapshotRow(
    dates: list[str],
    closes: list,
    highs: list,
    lows: list,
    vols: list,
    *,
    marketCap: float | None = None,
) -> dict:
    """한 종목의 일별 이력에서 시세 요약 행을 계산한다.

    수익률은 1개월, 3개월, 1년 전 같은 날(휴장일이면 직전 거래일) 종가와 비교하고, 52주 범위는 1년 전 같은 날의 다음
    거래일부터다. 거래가 없던 날은 고가와 저가가 0으로 온다. 52주 범위는 실제로 거래된 가격과 현재가로만 정한다.

    Args:
        dates: 거래일 ``YYYYMMDD`` 오름차순.
        closes: 종가 오름차순(결측 없음).
        highs: 고가 오름차순.
        lows: 저가 오름차순.
        vols: 거래량 오름차순.
        marketCap: 시가총액. 원천에 없으면 None.

    Returns:
        dict. currentPrice·marketCap·return1m/3m/1y(%)·volatility1y(%)·week52High/Low·volumeAvg30d(주)·
        foreignPct·beta(원천에 없어 None)·priceUpdated. 현재가는 항상 52주 범위 안이다.

    Raises:
        IndexError: closes 가 비어 있으면.

    Example:
        >>> snapshotRow(["20261229", "20261230"], [10.0, 11.0], [10.5, 0], [9.5, 0], [100, 0])["week52Low"]
        9.5
    """
    last = datetime.strptime(dates[-1], "%Y%m%d").date()
    returns = {}
    for name, months in _RET_MONTHS.items():
        at = bisect_right(dates, _monthsBefore(last, months))
        returns[name] = round((closes[-1] / closes[at - 1] - 1) * 100, 2) if at else None
    year = bisect_right(dates, _monthsBefore(last, 12))
    traded = [v for v in (closes[-1], *highs[year:], *lows[year:]) if v]
    vol30 = [v for v in vols[-30:] if v is not None]
    return {
        "currentPrice": closes[-1],
        "marketCap": marketCap,
        **returns,
        "volatility1y": _volatility1y(closes[max(year - 1, 0) :]),
        "week52High": max(traded),
        "week52Low": min(traded),
        "volumeAvg30d": int(sum(vol30) / len(vol30)) if vol30 else None,
        "foreignPct": None,
        "beta": None,
        "priceUpdated": dates[-1],
    }


def _asOf(rows: dict[str, dict]) -> tuple[str, int]:
    """기준일과 그 전 일주일 안에 가격이 있는 종목 수(상장이 끝난 종목을 제외한다).

    몇 종목만 최신인 발행본에 속지 않도록 기준일은 가장 많은 종목의 날짜로 정한다.
    """
    asOf = Counter(row["priceUpdated"] for row in rows.values()).most_common(1)[0][0]
    since = (datetime.strptime(asOf, "%Y%m%d") - timedelta(days=7)).strftime("%Y%m%d")
    return asOf, sum(row["priceUpdated"] >= since for row in rows.values())


def checkSnapshot(
    rows: dict[str, dict],
    *,
    today: date,
    previous: dict[str, dict] | None = None,
    historyEnd: str | None = None,
) -> list[str]:
    """발행하면 안 되는 이유를 모두 반환한다. 빈 목록이면 발행할 수 있다.

    Args:
        rows: ``{종목: snapshotRow}``.
        today: 실행일.
        previous: 직전 발행본의 행. 첫 발행은 None. 상장이 끝나 기준일이 오래된 종목은 세지 않는다.
        historyEnd: 일별 이력의 마지막 날. 마지막 종가를 다른 원천에서 받으면 이력이 중단돼도 행의 기준일은 최신이므로
            따로 확인한다. None 이면 행의 기준일.

    Returns:
        list[str]. 일별 자료 정지, 52주 범위를 벗어난 현재가, 종목 수 감소.

    Raises:
        KeyError: 행에 필수 키가 없으면.

    Example:
        >>> checkSnapshot({}, today=date(2027, 1, 1))
        ['종목이 없습니다']
    """
    if not rows:
        return ["종목이 없습니다"]
    problems = []
    asOf, count = _asOf(rows)
    before = _asOf(previous)[1] if previous else 0
    end = historyEnd or asOf
    stale = staleWeekdays(end, today)
    if stale > MAX_STALE_WEEKDAYS:
        problems.append(f"{end} 이후 평일 {stale}일의 자료가 없습니다")
    outside = [
        code
        for code, row in rows.items()
        if row["week52High"] is not None and not row["week52Low"] <= row["currentPrice"] <= row["week52High"]
    ]
    if outside:
        problems.append(f"현재가가 52주 범위 밖인 종목이 {len(outside)}개입니다({', '.join(outside[:5])})")
    if count < before * _MIN_COUNT_RATIO:
        problems.append(f"가격이 있는 종목이 직전 발행본 {before}개에서 {count}개로 줄었습니다")
    return problems
