"""성장성 스캔 -- 매출/영업이익/순이익 CAGR + 성장 패턴 분류."""

from __future__ import annotations

import polars as pl

from dartlab.providers.dart.finance.accounts import NI_IDS, NI_NMS, OP_IDS, OP_NMS, REVENUE_IDS, REVENUE_NMS
from dartlab.providers.dart.finance.periodAmounts import latestAccountValues
from dartlab.scan.io.parquet import financeAccountRows

_GROWTH_ACCOUNTS = {
    "_revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"}),
    "_operatingIncome": (OP_IDS, OP_NMS, {"IS", "CIS"}),
    "_netIncome": (NI_IDS, NI_NMS, {"IS", "CIS"}),
}

_GROWTH_SCHEMA = {
    "stockCode": pl.Utf8,
    "revenue": pl.Float64,
    "revenueCagr": pl.Float64,
    "opIncomeCagr": pl.Float64,
    "netIncomeCagr": pl.Float64,
    "years": pl.Int64,
    "grade": pl.Utf8,
    "pattern": pl.Utf8,
}


def _emptyGrowthFrame() -> pl.DataFrame:
    return pl.DataFrame(schema=_GROWTH_SCHEMA)


def _gradeGrowth(revCagr: float | None, opCagr: float | None) -> str:
    """매출·영업이익 CAGR 중 높은 값으로 성장성 등급 분류.

    Parameters
    ----------
    revCagr : float | None
        매출액 연평균 복합성장률 (%).
    opCagr : float | None
        영업이익 연평균 복합성장률 (%).

    Returns
    -------
    grade : str
        성장성 등급. 다음 중 하나:
        - ``"고성장"`` : best >= 20 (%)
        - ``"성장"``   : 10 <= best < 20 (%)
        - ``"정체"``   : 0 <= best < 10 (%)
        - ``"역성장"`` : -10 <= best < 0 (%)
        - ``"급감"``   : best < -10 (%)
    """
    values = [value for value in (revCagr, opCagr) if value is not None]
    if not values:
        return "자료부족"
    best = max(values)
    if best >= 20:
        return "고성장"
    if best >= 10:
        return "성장"
    if best >= 0:
        return "정체"
    if best >= -10:
        return "역성장"
    return "급감"


def _classifyPattern(revCagr: float | None, opCagr: float | None, niCagr: float | None) -> str:
    """매출·영업이익·순이익 CAGR 조합으로 성장 패턴 분류.

    Parameters
    ----------
    revCagr : float | None
        매출액 CAGR (%). None 이면 자료부족으로 취급.
    opCagr : float | None
        영업이익 CAGR (%). None 이면 자료부족으로 취급.
    niCagr : float | None
        순이익 CAGR (%). None 이면 필요한 판정에서 자료부족으로 취급.

    Returns
    -------
    pattern : str
        성장 패턴명. 다음 중 하나:
        - ``"균형성장"``   : 매출·영업·순이익 모두 > 5 %
        - ``"수익개선"``   : 매출 > 5 % 이고 영업이익률이 매출 성장을 상회
        - ``"외형성장"``   : 매출 > 5 % 이나 영업이익 역성장
        - ``"구조조정"``   : 매출 역성장이나 영업이익 흑자 전환
        - ``"전면역성장"`` : 매출·영업이익 모두 < -5 %
        - ``"혼합"``       : 위 패턴에 해당하지 않는 경우
    """
    if revCagr is None or opCagr is None:
        return "자료부족"
    r = revCagr
    o = opCagr
    n = niCagr

    if n is not None and r > 5 and o > 5 and n > 5:
        return "균형성장"
    if r > 5 and o > r:
        return "수익개선"
    if r > 5 and o < 0:
        return "외형성장"
    if r < -5 and o > 0:
        return "구조조정"
    if r < -5 and o < -5:
        return "전면역성장"
    return "혼합" if n is not None else "자료부족"


def scanGrowth(*, verbose: bool = True) -> pl.DataFrame:
    """전종목 성장성 스캔 — 매출/영업이익/순이익 3 년 CAGR + 등급 + 성장 패턴.

    Parameters
    ----------
    verbose : bool, default True
        진행 라인을 ``logger.info`` 로 출력.

    Returns
    -------
    pl.DataFrame
        stockCode : str — 종목코드
        revenueCagr : float | None — 매출 3 년 CAGR (%)
        opIncomeCagr : float | None — 영업이익 3 년 CAGR (%)
        netIncomeCagr : float | None — 순이익 3 년 CAGR (%)
        grade : str — 성장성 등급 (고성장/안정성장/저성장/역성장 등)
        pattern : str — 성장 패턴 (6 종 분류)

    Raises
    ------
    polars.PolarsError
        scan finance.parquet 손상 또는 회사별 원본 파일 읽기 실패.

    Examples
    --------
    >>> import dartlab
    >>> df = dartlab.scan("growth")
    >>> df.filter(pl.col("등급") == "고성장").head()

    Capabilities:
        - 전종목 finance.parquet 에서 종목별 매출/영업이익/순이익 3 년 CAGR 계산 → 등급 +
          패턴 분류 (수익개선/외형성장/구조조정/전면역성장/혼합/안정).
        - 매출 + 영업이익 부호 / 크기 조합으로 패턴 6 종 분기.

    AIContext:
        Agent 가 ``dartlab.scan("growth")`` 호출 시 본 함수 dispatch. "고성장 종목" 스크리닝,
        "구조조정 종목" (매출 하락 + 영업이익 상승) watchlist, 성장 패턴 cross-company source.

    Guide:
        - CAGR 3 년 = 최근 12개월과 3년 전 같은 분기의 12개월 사이. 3년 전 자료가 없는 종목은
          2년 전, 1년 전 순서로 비교하고 실제 기간을 ``years`` 에 적는다.
        - 패턴 "구조조정" 은 매출 하락에도 영업이익 개선 — 비용 효율화 신호로 인용 가능.

    When:
        대시보드 growth 카드 빌드 시. 성장 패턴 cross-company 분석 시.

    How:
        ``financeAccountRows`` 가 계정 행을 읽고 ``latestAccountValues`` 가 현재와 과거의 12개월
        금액을 만든다 → CAGR + 등급/패턴 분기.

    Requires:
        - 로컬 ``data/dart/scan/finance.parquet`` (``buildFinance`` 산출) 또는
          ``data/dart/finance/{stockCode}.parquet`` (fallback)

    SeeAlso:
        - :func:`dartlab.scan.financial.profitability.scanProfitability` — financial 동료 axis
        - :func:`dartlab.scan.dividendTrend.scanDividendTrend` — 배당 시계열 (별도 axis)
    """
    return _computeGrowth(financeAccountRows(_GROWTH_ACCOUNTS), "stockCode")


def _computeGrowth(target: pl.DataFrame, scCol: str) -> pl.DataFrame:
    """종목별 매출·영업이익·순이익 3년 CAGR 을 계산하고 등급·패턴을 부여.

    Parameters
    ----------
    target : pl.DataFrame
        손익계산서(IS/CIS) 행만 포함된 DataFrame.
        필수 컬럼: ``bsns_year``, ``account_id``, ``account_nm``, ``thstrm_amount``.
    scCol : str
        종목코드 컬럼명 (``"stockCode"``).

    Returns
    -------
    pl.DataFrame
        종목별 성장성 지표. 컬럼:

        - stockCode : str — 종목코드
        - revenue : float: 최근 12개월 매출액 (원)
        - revenueCagr : float — 매출액 CAGR (%)
        - opIncomeCagr : float — 영업이익 CAGR (%)
        - netIncomeCagr : float — 순이익 CAGR (%)
        - years : int — CAGR 계산 기간 (년)
        - grade : str — 성장성 등급 (고성장/성장/정체/역성장/급감)
        - pattern : str — 성장 패턴 (균형성장/수익개선/외형성장/구조조정/전면역성장/혼합)
    """
    required = {scCol, "bsns_year", "account_id", "account_nm", "thstrm_amount"}
    if target.is_empty() or not required.issubset(set(target.columns)):
        return _emptyGrowthFrame()

    latest = latestAccountValues(target, _GROWTH_ACCOUNTS)
    # 3년 전 같은 분기의 12개월과 비교한다. 3년 전 자료가 없는 회사는 2년 전, 1년 전 순서로 비교한다.
    bases = [
        latestAccountValues(target, _GROWTH_ACCOUNTS, yearsBack=years)
        .filter(pl.any_horizontal(pl.col(*_GROWTH_ACCOUNTS).is_not_null()))
        .select(
            scCol,
            pl.lit(years, dtype=pl.Int64).alias("years"),
            *[pl.col(name).alias(f"{name}Old") for name in _GROWTH_ACCOUNTS],
        )
        for years in (3, 2, 1)
    ]
    base = pl.concat(bases).unique(subset=scCol, keep="first", maintain_order=True)
    result = latest.rename({name: f"{name}Now" for name in _GROWTH_ACCOUNTS}).join(base, on=scCol)
    if result.is_empty():
        return _emptyGrowthFrame()

    exponent = pl.lit(1.0) / pl.col("years")

    def _cagr(old: str, new: str) -> pl.Expr:
        """양수인 시작값과 종료값에만 CAGR 벡터식을 적용한다."""

        valid = (pl.col(old) > 0) & (pl.col(new) > 0)
        return pl.when(valid).then(((pl.col(new) / pl.col(old)).pow(exponent) - 1).mul(100).round(1))

    result = result.with_columns(
        pl.col("_revenueNow").round(0).alias("revenue"),
        _cagr("_revenueOld", "_revenueNow").alias("revenueCagr"),
        _cagr("_operatingIncomeOld", "_operatingIncomeNow").alias("opIncomeCagr"),
        _cagr("_netIncomeOld", "_netIncomeNow").alias("netIncomeCagr"),
    )
    best = pl.max_horizontal("revenueCagr", "opIncomeCagr")
    result = result.with_columns(
        pl.when(best.is_null())
        .then(pl.lit("자료부족"))
        .when(best >= 20)
        .then(pl.lit("고성장"))
        .when(best >= 10)
        .then(pl.lit("성장"))
        .when(best >= 0)
        .then(pl.lit("정체"))
        .when(best >= -10)
        .then(pl.lit("역성장"))
        .otherwise(pl.lit("급감"))
        .alias("grade"),
        pl.when(pl.col("revenueCagr").is_null() | pl.col("opIncomeCagr").is_null())
        .then(pl.lit("자료부족"))
        .when(
            pl.col("netIncomeCagr").is_not_null()
            & (pl.col("revenueCagr") > 5)
            & (pl.col("opIncomeCagr") > 5)
            & (pl.col("netIncomeCagr") > 5)
        )
        .then(pl.lit("균형성장"))
        .when((pl.col("revenueCagr") > 5) & (pl.col("opIncomeCagr") > pl.col("revenueCagr")))
        .then(pl.lit("수익개선"))
        .when((pl.col("revenueCagr") > 5) & (pl.col("opIncomeCagr") < 0))
        .then(pl.lit("외형성장"))
        .when((pl.col("revenueCagr") < -5) & (pl.col("opIncomeCagr") > 0))
        .then(pl.lit("구조조정"))
        .when((pl.col("revenueCagr") < -5) & (pl.col("opIncomeCagr") < -5))
        .then(pl.lit("전면역성장"))
        .when(pl.col("netIncomeCagr").is_not_null())
        .then(pl.lit("혼합"))
        .otherwise(pl.lit("자료부족"))
        .alias("pattern"),
    )
    return (
        result.filter(
            pl.any_horizontal(
                pl.col("revenueCagr").is_not_null(),
                pl.col("opIncomeCagr").is_not_null(),
                pl.col("netIncomeCagr").is_not_null(),
            )
        )
        .select(*_GROWTH_SCHEMA)
        .with_columns(pl.col(name).cast(dtype) for name, dtype in _GROWTH_SCHEMA.items())
        .sort("stockCode")
    )


__all__ = ["scanGrowth"]
