"""분기 말마다 계산한 과거 PER과 PBR.

비율 패널(`company.panel("ratios")`)은 재무제표 항목만으로 계산해 주가가 들어간 배수가 없다. 이 모듈은
KRX 일별 시가총액에서 분기 말 이전 마지막 거래일의 값을 읽고, 보통주와 우선주 시가총액을 더한 다음
그 분기까지 최근 4개 분기 지배주주 순이익(PER)과 그 분기 말 지배주주 자본(PBR)으로 나눈다. 지배주주
순이익과 자본에는 우선주 주주 몫도 들어 있어 시가총액에 우선주를 더해야 같은 기준이 된다. 최근 4개 분기
합이 적자인 분기는 PER을 계산하지 않는다. 현재 값은 마지막 거래일 시가총액과 마지막으로 공시된 분기
실적으로 계산한다.
"""

from __future__ import annotations

import logging
import re
from bisect import bisect_right
from datetime import date, timedelta
from typing import Any

_log = logging.getLogger(__name__)

# KRX 보통주 종목코드는 0으로 끝나고, 같은 회사의 우선주는 앞 5자리가 같고 끝이 5·7·9(신형 우선주는 K·L)다.
_PREFERRED_SUFFIXES = ("5", "7", "9", "K", "L")
_QUARTER = re.compile(r"(\d{4})-?Q([1-4])")
_QUARTER_END = {"1": (3, 31), "2": (6, 30), "3": (9, 30), "4": (12, 31)}
# 분기 말 이전 마지막 거래일이 이보다 멀면 그 분기의 시가총액이 없는 것으로 본다(긴 연휴도 열흘 안이다).
_MAX_GAP_DAYS = 10


def _quarterEnd(label: str) -> date | None:
    """'2026-Q3' 또는 '2026Q3'을 그 분기 말일로 바꾼다."""
    m = _QUARTER.fullmatch(str(label))
    if not m:
        return None
    month, day = _QUARTER_END[m.group(2)]
    return date(int(m.group(1)), month, day)


def _label(period: str) -> str:
    """'2026-Q3' 을 '2026Q3' 으로 적는다."""
    return str(period).replace("-", "")


def shareCodes(stockCode: str) -> list[str]:
    """보통주 종목코드와 같은 회사 우선주 종목코드 후보."""
    code = str(stockCode or "")
    if len(code) != 6 or not code.endswith("0"):
        return [code] if code else []
    return [code] + [code[:5] + suffix for suffix in _PREFERRED_SUFFIXES]


def dailyMarketCap(stockCode: str, start: date) -> list[tuple[date, float]] | None:
    """거래일마다 보통주와 우선주 시가총액의 합(원). 보통주가 거래된 날만 남긴다.

    시세 원본을 읽지 못하면 None 이고, 읽었지만 거래일이 없으면 빈 목록이다.
    """
    import polars as pl

    from dartlab.core.di import getQuantAccessor

    codes = shareCodes(stockCode)
    if not codes:
        return []
    try:
        df = getQuantAccessor().fetchUniverseBulk(
            stockCodes=codes, columns=["MKTCAP"], start=start.isoformat(), adjustment="raw"
        )
    except (OSError, RuntimeError, ValueError) as exc:
        _log.warning("시가총액 이력을 읽지 못함 %s: %s", stockCode, exc)
        return None
    if df is None or df.is_empty() or "MKTCAP" not in df.columns:
        return []
    daily = (
        df.group_by("BAS_DD")
        .agg(
            pl.col("MKTCAP").cast(pl.Float64).sum().alias("cap"),
            (pl.col("ISU_CD") == codes[0]).any().alias("common"),
        )
        .filter(pl.col("common") & (pl.col("cap") > 0))
        .with_columns(pl.col("BAS_DD").str.to_date("%Y%m%d", strict=False).alias("day"))
        .drop_nulls("day")
        .sort("day")
    )
    return list(zip(daily["day"].to_list(), daily["cap"].to_list()))


def _capAt(days: list[date], caps: list[float], end: date) -> float | None:
    """end 이전 마지막 거래일의 시가총액. 열흘 넘게 거래가 없었으면 None."""
    i = bisect_right(days, end) - 1
    if i < 0 or (end - days[i]).days > _MAX_GAP_DAYS:
        return None
    return caps[i]


def _quarterIndex(label: str) -> int | None:
    """분기 라벨을 연속 정수(연도*4+분기)로 바꾼다."""
    m = _QUARTER.fullmatch(str(label))
    return int(m.group(1)) * 4 + int(m.group(2)) if m else None


def _ttm(values: list[float | None], i: int, periods: list[str] | None = None) -> float | None:
    """i 분기까지 최근 4개 분기 합. 하나라도 비었거나 4개 분기가 이어지지 않으면 None.

    분기 시계열에서 분기가 통째로 빠진 회사(리노공업 2024Q4)는 앞 4개 칸이 연속 분기가 아니다.
    """
    if i < 3:
        return None
    window = [v for v in values[i - 3 : i + 1] if v is not None]
    if len(window) != 4:
        return None
    if periods is not None:
        idx = [q for p in periods[i - 3 : i + 1] if (q := _quarterIndex(p)) is not None]
        if len(idx) != 4 or any(b - a != 1 for a, b in zip(idx, idx[1:])):
            return None
    return float(sum(window))


def multiplesFromInputs(
    periods: list[str],
    parentProfit: list[float | None],
    parentEquity: list[float | None],
    marketCaps: list[tuple[date, float]],
    *,
    asOf: date | None = None,
) -> dict | None:
    """분기 라벨, 분기마다의 지배주주 순이익과 자본, 일별 시가총액으로 PER·PBR 시계열과 현재 값을 만든다.

    asOf 가 없으면 현재 값은 마지막 거래일 시가총액과 마지막 공시 분기 실적이다. asOf 가 있으면 그날까지의
    분기와 거래일만 쓴다.

    Returns:
        ``{"per": [(분기, 값)], "pbr": [(분기, 값)], "lossQuarters": int, "current": {...}}``.
        시가총액이나 분기 실적이 없으면 None.
    """
    if not periods or not marketCaps:
        return None
    caps = sorted(marketCaps)
    if asOf is not None:
        caps = [(d, v) for d, v in caps if d <= asOf]
    if not caps:
        return None
    days = [d for d, _ in caps]
    values = [v for _, v in caps]

    perRows: list[tuple[str, float]] = []
    pbrRows: list[tuple[str, float]] = []
    lossQuarters = 0
    latest: str | None = None
    lastProfit: float | None = None
    lastEquity: float | None = None
    for i, period in enumerate(periods):
        end = _quarterEnd(period)
        if end is None or (asOf is not None and end > asOf):
            continue
        ttm = _ttm(parentProfit, i, periods)
        equity = parentEquity[i] if i < len(parentEquity) else None
        # 현재 값은 마지막 분기 실적으로만 계산한다. 마지막 분기가 비었는데 몇 년 전 실적을 쓰면 틀린 배수가 된다.
        latest, lastProfit = _label(period), ttm
        lastEquity = float(equity) if equity is not None and equity > 0 else None
        cap = _capAt(days, values, end)
        if cap is None:
            continue
        if ttm is not None:
            if ttm > 0:
                perRows.append((_label(period), cap / ttm))
            else:
                lossQuarters += 1
        if equity is not None and equity > 0:
            pbrRows.append((_label(period), cap / float(equity)))

    if latest is None:
        return None
    capDay, capNow = days[-1], values[-1]
    current: dict[str, Any] = {
        "date": capDay.isoformat(),
        "marketCap": capNow,
        "period": latest,
        "ttmProfit": lastProfit,
        "equity": lastEquity,
        "per": capNow / lastProfit if lastProfit is not None and lastProfit > 0 else None,
        "pbr": capNow / lastEquity if lastEquity is not None else None,
    }
    return {"per": perRows, "pbr": pbrRows, "lossQuarters": lossQuarters, "current": current}


def multipleHistory(company: Any, *, basePeriod: str | None = None) -> dict | None:
    """회사의 분기 재무 시계열과 KRX 시가총액으로 과거 PER·PBR 시계열을 만든다.

    원화로 공시하는 국내 상장사만 계산한다. basePeriod 를 주면 그 분기 말까지만 쓴다.
    """
    stockCode = getattr(company, "stockCode", None)
    if not stockCode or (getattr(company, "currency", "KRW") or "KRW") != "KRW":
        return None
    from dartlab.analysis.financial._valuationInputs import _splitSeries
    from dartlab.analysis.valuation._parentBasis import parentEquityValues, parentProfitValues

    try:
        series, periods = _splitSeries(company._buildFinanceSeries(freq="Q"))
    except (ValueError, KeyError, AttributeError):
        return None
    if not series or not periods:
        return None
    ends = [e for e in (_quarterEnd(p) for p in periods) if e is not None]
    if not ends:
        return None
    asOf = _quarterEnd(basePeriod) if basePeriod else None
    if basePeriod and asOf is None and re.fullmatch(r"\d{4}", str(basePeriod)):
        asOf = date(int(basePeriod), 12, 31)
    caps = dailyMarketCap(str(stockCode), min(ends) - timedelta(days=_MAX_GAP_DAYS + 5))
    if caps is None:
        return None
    return multiplesFromInputs(
        [str(p) for p in periods],
        list(parentProfitValues(series)),
        list(parentEquityValues(series)),
        caps,
        asOf=asOf,
    )
