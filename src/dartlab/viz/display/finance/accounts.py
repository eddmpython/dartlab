"""K-IFRS 표준 항목 28 종 + 시리즈 추출.

회사마다 account_nm 이 다름 (카카오 "영업수익" vs 삼성 "매출액").
IFRS taxonomy account_id 우선 + account_nm 키워드 fallback.

Returns 형식 통일: extractSeries 는 list[float|None] 반환 (periods 길이 일치).
"""

from __future__ import annotations

from typing import Iterable

import polars as pl

from dartlab.core.accounts.standards import STANDARDS as _STANDARDS
from dartlab.core.accounts.standards import StandardAccount as StandardAccount

_BY_KEY: dict[str, StandardAccount] = {s.key: s for s in _STANDARDS}


def listStandards(sjDiv: str | None = None) -> list[StandardAccount]:
    """표준 항목 카탈로그. sjDiv (BS/IS/CF) 지정 시 해당 영역만."""
    if sjDiv is None:
        return list(_STANDARDS)
    return [s for s in _STANDARDS if s.sjDiv == sjDiv]


def standard(key: str) -> StandardAccount:
    """key 로 표준 항목 1 개 조회."""
    return _BY_KEY[key]


def isStockKey(key: str) -> bool:
    """key 가 BS (stock — 시점값) 항목인지. ratio 분모 평균자본 자동 판정용."""
    sa = _BY_KEY.get(key)
    return sa is not None and sa.sjDiv == "BS"


def allStock(keys: Iterable[str]) -> bool:
    """keys 모두 BS 항목인지. 한 개라도 미정의 / flow 면 False."""
    keys_list = list(keys)
    if not keys_list:
        return False
    return all(isStockKey(k) for k in keys_list)


def extractSeries(
    norm: pl.DataFrame,
    key: str,
    periods: Iterable[str],
    *,
    fsDiv: str = "CFS",
) -> list[float | None]:
    """표준 항목 N 기간 값 추출 (list 반환, periods 길이 일치).

    fsDiv: CFS (연결) 우선, 없으면 OFS (별도) fallback.
    accountId IFRS 매칭 우선, 안되면 accountNm 키워드 매칭.
    """
    periods_list = list(periods)
    if norm is None or norm.height == 0:
        return [None] * len(periods_list)
    sa = _BY_KEY.get(key)
    if sa is None:
        return [None] * len(periods_list)

    sub = norm.filter(
        (pl.col("sjDiv") == sa.sjDiv) & (pl.col("fsDiv") == fsDiv) & (pl.col("period").is_in(periods_list))
    )
    if sub.height == 0 and fsDiv == "CFS":
        sub = norm.filter(
            (pl.col("sjDiv") == sa.sjDiv) & (pl.col("fsDiv") == "OFS") & (pl.col("period").is_in(periods_list))
        )
    if sub.height == 0:
        return [None] * len(periods_list)

    idCond = pl.col("accountId").is_in(list(sa.ifrsIds)) if sa.ifrsIds else pl.lit(False)
    nmCond = pl.lit(False)
    for kw in sa.nameKeywords:
        nmCond = nmCond | (pl.col("accountNm").str.strip_chars() == kw)
    cond = idCond | nmCond
    matched = sub.filter(cond)
    if matched.height == 0:
        return [None] * len(periods_list)

    matched = matched.with_columns(pl.when(idCond).then(2).when(nmCond).then(1).otherwise(0).alias("_priority"))
    agg = (
        matched.sort(["_priority", "ord"], descending=[True, False], nulls_last=True)
        .group_by("period")
        .agg(pl.col("amount").first().alias("amount"))
    )
    lookup = dict(zip(agg["period"].to_list(), agg["amount"].to_list(), strict=True))
    return [lookup.get(p) for p in periods_list]
