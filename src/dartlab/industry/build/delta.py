"""전년 대비 재무 변화의 사전 계산. 산업지도, 스캔, 터미널, 변화 목록이 같은 값을 읽는다."""

from __future__ import annotations

from typing import Any

import polars as pl

from dartlab.scan.financial.profitability import PROFIT_ACCOUNTS, profitRatios
from dartlab.scan.io.accounts import LIABILITY_IDS, LIABILITY_NMS, latestAccountValues
from dartlab.scan.io.parquet import financeAccountRows

_ACCOUNTS = {**PROFIT_ACCOUNTS, "_liabilities": (LIABILITY_IDS, LIABILITY_NMS, {"BS"})}
_REVENUE = {"_revenue": PROFIT_ACCOUNTS["_revenue"]}
_RATIOS = ("roe", "opMargin", "netMargin", "debtRatio")


def computeYoyDelta() -> dict[str, dict[str, Any]]:
    """전종목의 전년 대비 재무 변화를 계산한다.

    매출은 최신 분기와 작년 같은 분기를 비교한다. ROE와 이익률은 최근 12개월과 1년 전 시점의 12개월을,
    부채비율은 최신 기말과 1년 전 같은 분기말을 비교한다.

    Returns:
        종목코드 → ``{roeDelta, opMarginDelta, netMarginDelta, debtRatioDelta}`` (%p), ``revenueYoyPct`` (%),
        ``asOf`` 와 ``priorAsOf`` (예: ``"2026Q3"``, ``"2025Q3"``). 비교할 자료가 없는 항목은 ``None`` 이고,
        모든 항목이 없는 회사는 포함하지 않는다.

    Raises:
        ScanDataError: finance prebuild나 원본 파일이 손상됐거나 필수 열이 없는 경우.

    Example:
        >>> computeYoyDelta()["000660"]["revenueYoyPct"]  # doctest: +SKIP
        327.9

    SeeAlso:
        :func:`dartlab.scan.io.accounts.latestAccountValues`: 최신 기준의 계산 규칙.
    """
    return _yoyDelta(financeAccountRows(_ACCOUNTS))


def _yoyDelta(rows: pl.DataFrame) -> dict[str, dict[str, Any]]:
    """계정 행에서 회사별 전년 대비 변화를 계산한다."""

    def ratios(yearsBack: int) -> pl.DataFrame:
        values = profitRatios(latestAccountValues(rows, _ACCOUNTS, yearsBack=yearsBack))
        debtRatio = pl.when(pl.col("_equity") > 1e6).then((pl.col("_liabilities") / pl.col("_equity") * 100).round(1))
        return values.with_columns(debtRatio.alias("debtRatio")).select("stockCode", "asOf", *_RATIOS)

    def quarterRevenue(yearsBack: int) -> pl.DataFrame:
        return latestAccountValues(rows, _REVENUE, yearsBack=yearsBack, window="quarter").select(
            "stockCode", "_revenue"
        )

    compared = (
        ratios(0)
        .join(ratios(1), on="stockCode", suffix="Prior")
        .join(quarterRevenue(0), on="stockCode", how="left")
        .join(quarterRevenue(1), on="stockCode", how="left", suffix="Prior")
    )
    revenuePrior = pl.col("_revenuePrior")
    changes = [(pl.col(name) - pl.col(f"{name}Prior")).round(1).alias(f"{name}Delta") for name in _RATIOS]
    changes.append(
        pl.when(revenuePrior > 0).then(((pl.col("_revenue") / revenuePrior - 1) * 100).round(1)).alias("revenueYoyPct")
    )
    fields = [f"{name}Delta" for name in _RATIOS] + ["revenueYoyPct"]
    table = compared.select("stockCode", "asOf", pl.col("asOfPrior").alias("priorAsOf"), *changes).filter(
        pl.any_horizontal(pl.col(fields).is_not_null())
    )
    return {row.pop("stockCode"): row for row in table.iter_rows(named=True)}
