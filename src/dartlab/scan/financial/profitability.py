"""수익성 스캔 -- 영업이익률/순이익률/ROE/ROA + 섹터 대비 위치 + 등급."""

from __future__ import annotations

import polars as pl

from dartlab.providers.dart.finance.accounts import (
    EQ_IDS,
    EQ_NMS,
    EQ_OWNERS_IDS,
    EQ_OWNERS_NMS,
    NI_IDS,
    NI_NMS,
    NI_OWNERS_IDS,
    NI_OWNERS_NMS,
    OP_IDS,
    OP_NMS,
    REVENUE_IDS,
    REVENUE_NMS,
    TA_IDS,
    TA_NMS,
)
from dartlab.providers.dart.finance.periodAmounts import latestAccountValues
from dartlab.scan.io.parquet import financeAccountRows

_INCOME = {"IS", "CIS"}
PROFIT_ACCOUNTS = {
    "_revenue": (REVENUE_IDS, REVENUE_NMS, _INCOME),
    "_operatingIncome": (OP_IDS, OP_NMS, _INCOME),
    "_netIncome": (NI_IDS, NI_NMS, _INCOME),
    "_ownersNetIncome": (NI_OWNERS_IDS, NI_OWNERS_NMS, _INCOME),
    "_assets": (TA_IDS, TA_NMS, {"BS"}),
    "_equity": (EQ_IDS, EQ_NMS, {"BS"}),
    "_ownersEquity": (EQ_OWNERS_IDS, EQ_OWNERS_NMS, {"BS"}),
}

_PROFITABILITY_SCHEMA = {
    "stockCode": pl.Utf8,
    "opMargin": pl.Float64,
    "netMargin": pl.Float64,
    "roe": pl.Float64,
    "roa": pl.Float64,
    "grade": pl.Utf8,
    "nonRecurring": pl.Boolean,
}


def _emptyProfitabilityFrame() -> pl.DataFrame:
    return pl.DataFrame(schema=_PROFITABILITY_SCHEMA)


def _gradeProfitability(opMargin: float | None, roe: float | None) -> str:
    """영업이익률·ROE 중 높은 값으로 수익성 등급 분류.

    Parameters
    ----------
    opMargin : float | None
        영업이익률 (%).
    roe : float | None
        자기자본이익률 (%).

    Returns
    -------
    grade : str
        수익성 등급. 다음 중 하나:
        - ``"우수"``   : best >= 20 (%)
        - ``"양호"``   : 10 <= best < 20 (%)
        - ``"보통"``   : 5 <= best < 10 (%)
        - ``"저수익"`` : 0 <= best < 5 (%)
        - ``"적자"``   : best < 0 (%)
    """
    values = [value for value in (opMargin, roe) if value is not None]
    if not values:
        return "자료부족"
    best = max(values)
    if best >= 20:
        return "우수"
    if best >= 10:
        return "양호"
    if best >= 5:
        return "보통"
    if best >= 0:
        return "저수익"
    return "적자"


def scanProfitability(*, verbose: bool = True) -> pl.DataFrame:
    """전종목 수익성 스캔 — 영업이익률/순이익률/ROE/ROA + 등급.

    Parameters
    ----------
    verbose : bool, default True
        진행 라인을 ``logger.info`` 로 출력.

    Returns
    -------
    pl.DataFrame
        stockCode : str — 종목코드
        opMargin : float | None: 영업이익률 (%, 최근 12개월 영업이익/매출×100)
        netMargin : float | None: 순이익률 (%, 최근 12개월 당기순이익/매출×100)
        roe : float | None: 자기자본이익률 (%, 최근 12개월 지배주주순이익/최신 기말 지배주주지분×100)
        roa : float | None: 총자산이익률 (%, 최근 12개월 당기순이익/최신 기말 자산×100)
        grade : str — 수익성 등급 (우수/양호/보통/주의/적자)

    Raises
    ------
    polars.PolarsError
        scan finance.parquet 손상 또는 회사별 원본 파일 읽기 실패.

    Examples
    --------
    >>> import dartlab
    >>> df = dartlab.scan("profitability")
    >>> df.sort("ROE", descending=True).head()

    Capabilities:
        - 전종목 finance.parquet 에서 종목별 매출/영업이익/순이익/자산/자본 합산 → 4 지표
          (영업이익률/순이익률/ROE/ROA) + 5 단계 등급 (우수/양호/보통/저수익/적자).
        - prebuild 합본을 읽고, 합본이 없으면 회사별 원본 파일을 읽는다 (``financeAccountRows``).

    AIContext:
        Agent 가 ``dartlab.scan("profitability")`` 호출 시 본 함수 dispatch. "ROE 상위 종목"
        스크리닝, "고마진 회사" 비교, 1 사 수익성 등급 source. financial 7 axis 중 가장 빈번.

    Guide:
        - 등급 기준은 4 지표 중 max(opMargin, roe). 가장 좋은 지표 채택 — 부문별 특수성 흡수.
        - 결산월 환원 후 데이터라 비12월 결산도 캘린더 단면으로 비교 가능.

    When:
        대시보드 profitability 카드 빌드 시. cross-company 수익성 스크리닝 시.

    How:
        ``financeAccountRows`` 가 계정 행을 읽고 ``latestAccountValues`` 가 회사별 최근 12개월
        손익과 최신 기말 잔액을 만든다 → 4 지표 계산 + grade 분기.

    Requires:
        - 로컬 ``data/dart/scan/finance.parquet`` (``buildFinance`` 산출) 또는
          ``data/dart/finance/{stockCode}.parquet`` (fallback)
        - REVENUE/OP/NI/TA/EQ public 상수 (``scan.io.parquet``)

    SeeAlso:
        - :func:`dartlab.scan.financial.growth.scanGrowth` · :func:`scanQuality` —
          financial 7 axis 동료
        - :func:`dartlab.scan.builders.kr.core.buildFinance` — source 빌드
        - :func:`dartlab.scan.io.parquet.scanFinanceParquets` — LazyFrame helper
    """
    return _computeProfitability(financeAccountRows(PROFIT_ACCOUNTS), "stockCode")


def profitRatios(values: pl.DataFrame) -> pl.DataFrame:
    """``PROFIT_ACCOUNTS`` 금액 열에서 영업이익률, 순이익률, ROE, ROA(%)를 계산해 열로 추가한다.

    전년 대비 변화와 시장 내 위치도 이 식을 사용하므로 같은 회사의 비율이 화면마다 달라지지 않는다.

    Args:
        values: :func:`latestAccountValues` 가 ``PROFIT_ACCOUNTS`` 로 만든 회사별 금액.

    Returns:
        입력 열에 ``opMargin``, ``netMargin``, ``roe``, ``roa`` 를 추가한 DataFrame.
        매출이나 자본이 100만 원 이하이거나 음수이면 비율은 ``None`` 이다.
    """

    def _percent(numerator: str, denominator: str) -> pl.Expr:
        return pl.when(pl.col(denominator) > 1e6).then((pl.col(numerator) / pl.col(denominator) * 100).round(1))

    # ROE 는 지배주주순이익과 지배주주지분을 함께 사용한다. 지배주주 구분이 없는 회사(별도 재무제표)만 전체 금액이다.
    hasOwners = pl.col("_ownersNetIncome").is_not_null() & pl.col("_ownersEquity").is_not_null()
    return values.with_columns(
        _percent("_operatingIncome", "_revenue").alias("opMargin"),
        _percent("_netIncome", "_revenue").alias("netMargin"),
        pl.when(hasOwners)
        .then(_percent("_ownersNetIncome", "_ownersEquity"))
        .otherwise(_percent("_netIncome", "_equity"))
        .alias("roe"),
        _percent("_netIncome", "_assets").alias("roa"),
    )


def _computeProfitability(target: pl.DataFrame, scCol: str) -> pl.DataFrame:
    """최근 12개월 손익과 최신 기말 잔액으로 종목별 수익성 비율과 등급을 계산한다.

    Parameters
    ----------
    target : pl.DataFrame
        손익계산서(IS/CIS) + 재무상태표(BS) 행을 포함한 DataFrame.
        필수 컬럼: ``bsns_year``, ``account_id``, ``account_nm``, ``thstrm_amount``.
    scCol : str
        종목코드 컬럼명 (``"stockCode"``).

    Returns
    -------
    pl.DataFrame
        종목별 수익성 지표. 컬럼:

        - stockCode : str — 종목코드
        - opMargin : float — 영업이익률 (%)
        - netMargin : float — 순이익률 (%)
        - roe : float — 자기자본이익률 (%)
        - roa : float — 총자산이익률 (%)
        - grade : str — 수익성 등급 (우수/양호/보통/저수익/적자)
        - nonRecurring : bool — 비경상 이익 의심 여부 (순이익률이 영업이익률 대비 극단적으로 클 때 True)
    """
    required = {scCol, "bsns_year", "account_id", "account_nm", "thstrm_amount"}
    if target.is_empty() or not required.issubset(set(target.columns)):
        return _emptyProfitabilityFrame()

    result = profitRatios(latestAccountValues(target, PROFIT_ACCOUNTS))
    best = pl.max_horizontal("opMargin", "roe")
    result = (
        result.with_columns(
            pl.when(best.is_null())
            .then(pl.lit("자료부족"))
            .when(best >= 20)
            .then(pl.lit("우수"))
            .when(best >= 10)
            .then(pl.lit("양호"))
            .when(best >= 5)
            .then(pl.lit("보통"))
            .when(best >= 0)
            .then(pl.lit("저수익"))
            .otherwise(pl.lit("적자"))
            .alias("grade"),
            (
                pl.col("netMargin").is_not_null()
                & pl.col("opMargin").is_not_null()
                & (pl.col("netMargin").abs() > pl.col("opMargin").abs() * 3)
                & (pl.col("netMargin").abs() > 50)
            ).alias("nonRecurring"),
        )
        .filter(
            pl.any_horizontal(
                pl.col("opMargin").is_not_null(),
                pl.col("netMargin").is_not_null(),
                pl.col("roe").is_not_null(),
                pl.col("roa").is_not_null(),
            )
        )
        .select(*_PROFITABILITY_SCHEMA)
        .with_columns(pl.col(name).cast(dtype) for name, dtype in _PROFITABILITY_SCHEMA.items())
        .sort("stockCode")
    )
    return result


__all__ = ["scanProfitability"]
