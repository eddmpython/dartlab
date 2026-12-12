"""apiType별 시계열 피벗 함수."""

from __future__ import annotations

from typing import Optional

import polars as pl

from dartlab.providers._common.reportKinds import BOARD_DIRECTOR_KINDS, OUTSIDE_DIRECTOR_KINDS, votingCommonShare
from dartlab.providers.dart.report.extract import extractAnnual, extractClean
from dartlab.providers.dart.report.types import (
    AuditResult,
    DividendResult,
    EmployeeResult,
    ExecutiveResult,
    MajorHolderResult,
)


def pivotDividend(stockCode: str, *, baseDf: pl.DataFrame | None = None) -> DividendResult | None:
    """배당 시계열 (Q4 사업보고서 기준, 보통주).

    Args:
        stockCode: 인자.
        baseDf: 인자.

    Raises:
        없음.

    Example:
        >>> pivotDividend(...)

    Returns:
        DividendResult | None — 결과.
    """
    df = extractAnnual(stockCode, "dividend", quarterNum=4, baseDf=baseDf)
    if df is None:
        return None

    if "stock_knd" in df.columns:
        common = df.filter(pl.col("stock_knd") == "보통주")
        if common.is_empty():
            common = df
    else:
        common = df

    years = sorted(common["year"].unique().to_list())

    def _pickSeries(seName: str) -> list[Optional[float]]:
        rows = common.filter(pl.col("se").str.contains(seName))
        valMap: dict[int, Optional[float]] = {}
        for row in rows.iter_rows(named=True):
            valMap[row["year"]] = row.get("thstrm")
        return [valMap.get(y) for y in years]

    return DividendResult(
        years=years,
        dps=_pickSeries("현금배당금"),
        dividendYield=_pickSeries("현금배당수익률"),
        stockDividend=_pickSeries("주식배당"),
        stockDividendYield=_pickSeries("주식배당수익률"),
        df=common,
    )


def pivotEmployee(stockCode: str, *, baseDf: pl.DataFrame | None = None) -> EmployeeResult | None:
    """직원현황 시계열 (Q2 반기보고서 기준).

    Args:
        stockCode: 인자.
        baseDf: 인자.

    Raises:
        없음.

    Example:
        >>> pivotEmployee(...)

    Returns:
        EmployeeResult | None — 결과.
    """
    df = extractAnnual(stockCode, "employee", quarterNum=2, baseDf=baseDf)
    if df is None:
        return None

    totals = df.filter((pl.col("sexdstn").is_null()) | (pl.col("sexdstn") == "계") | (pl.col("sexdstn") == "합계"))

    if totals.is_empty():
        totals = (
            df.group_by(["year", "quarterNum"])
            .agg(
                [
                    pl.col("sm").sum().alias("sm"),
                    pl.col("fyer_salary_totamt").sum().alias("fyer_salary_totamt"),
                    pl.col("jan_salary_am").mean().alias("jan_salary_am"),
                ]
            )
            .sort("year")
        )

    years = sorted(totals["year"].unique().to_list())
    totalEmp: list[Optional[float]] = []
    avgSalary: list[Optional[float]] = []
    totalSalary: list[Optional[float]] = []

    for y in years:
        row = totals.filter(pl.col("year") == y)
        if row.is_empty():
            totalEmp.append(None)
            avgSalary.append(None)
            totalSalary.append(None)
        else:
            r = row.row(0, named=True)
            totalEmp.append(r.get("sm"))
            avgSalary.append(r.get("jan_salary_am"))
            totalSalary.append(r.get("fyer_salary_totamt"))

    return EmployeeResult(
        years=years,
        totalEmployee=totalEmp,
        avgMonthlySalary=avgSalary,
        totalAnnualSalary=totalSalary,
        df=df,
    )


def pivotMajorHolder(stockCode: str, *, baseDf: pl.DataFrame | None = None) -> MajorHolderResult | None:
    """최대주주현황 시계열 (Q2 반기보고서 기준, 의결권 있는 보통주).

    주식 종류를 '보통주' 대신 '의결권있는주식'처럼 적는 회사도 같은 기준으로 읽는다
    (``votingCommonShare``). 한 해에 계 행이 여러 개면 지분율이 있는 최신 접수본 행을 사용한다.

    Args:
        stockCode: 인자.
        baseDf: 인자.

    Raises:
        없음.

    Example:
        >>> pivotMajorHolder(...)

    Returns:
        MajorHolderResult | None — 결과.
    """
    df = extractAnnual(stockCode, "majorHolder", quarterNum=2, baseDf=baseDf)
    if df is None:
        return None

    if "stock_knd" in df.columns:
        common = df.filter(votingCommonShare())
        if common.is_empty():
            common = df
    else:
        common = df

    topRows = common.filter(pl.col("nm") == "계")
    if topRows.is_empty():
        topRows = common.filter(pl.col("rm") == "계")

    if topRows.is_empty():
        topRows = (
            common.filter(pl.col("nm") != "계")
            .group_by(["year", "quarterNum"])
            .agg(pl.col("trmend_posesn_stock_qota_rt").sum())
            .sort("year")
        )

    years = sorted(topRows["year"].unique().to_list())
    ratio: list[Optional[float]] = []
    for y in years:
        row = topRows.filter((pl.col("year") == y) & pl.col("trmend_posesn_stock_qota_rt").is_not_null())
        if "rcept_no" in row.columns:
            row = row.sort("rcept_no", descending=True)
        if row.is_empty():
            ratio.append(None)
        else:
            ratio.append(row.row(0, named=True).get("trmend_posesn_stock_qota_rt"))

    latestYear = years[-1] if years else None
    latestHolders: list[dict] = []
    if latestYear is not None:
        individuals = common.filter(
            (pl.col("year") == latestYear) & (pl.col("nm") != "계") & pl.col("nm").is_not_null()
        ).sort("trmend_posesn_stock_qota_rt", descending=True, nulls_last=True)

        for row in individuals.head(10).iter_rows(named=True):
            latestHolders.append(
                {
                    "name": row["nm"],
                    "relate": row.get("relate"),
                    "ratio": row.get("trmend_posesn_stock_qota_rt"),
                    "shares": row.get("trmend_posesn_stock_co"),
                }
            )

    return MajorHolderResult(
        years=years,
        totalShareRatio=ratio,
        latestHolders=latestHolders,
        df=common,
    )


def pivotExecutive(stockCode: str, *, baseDf: pl.DataFrame | None = None) -> ExecutiveResult | None:
    """임원현황 (최신 분기 기준).

    사외이사 수는 등기임원 구분의 사외이사와 독립이사(2026년 7월 시행 상법 개정 후 명칭)를
    함께 집계한다. ``boardCount`` 는 이사회 구성원(사내이사, 사외이사, 독립이사, 기타비상무이사)
    수이고 감사, 집행임원, 미등기임원은 넣지 않는다.

    Args:
        stockCode: 인자.
        baseDf: 인자.

    Raises:
        없음.

    Example:
        >>> pivotExecutive(...)

    Returns:
        ExecutiveResult | None — 결과.
    """
    df = extractClean(stockCode, "executive", baseDf=baseDf)
    if df is None:
        return None

    latestYear = df["year"].max()
    latestQ = df.filter(pl.col("year") == latestYear)["quarterNum"].max()
    latest = df.filter((pl.col("year") == latestYear) & (pl.col("quarterNum") == latestQ))

    if latest.is_empty():
        return None

    kind = pl.col("rgist_exctv_at")
    total = latest.height
    registered = latest.filter(kind == "사내이사").height
    outside = latest.filter(kind.is_in(OUTSIDE_DIRECTOR_KINDS)).height
    board = latest.filter(kind.is_in(BOARD_DIRECTOR_KINDS)).height

    return ExecutiveResult(
        df=latest,
        totalCount=total,
        registeredCount=registered,
        outsideCount=outside,
        boardCount=board,
    )


def pivotAudit(stockCode: str, *, baseDf: pl.DataFrame | None = None) -> AuditResult | None:
    """감사의견 시계열 (Q4 사업보고서 기준).

    Args:
        stockCode: 인자.
        baseDf: 인자.

    Raises:
        없음.

    Example:
        >>> pivotAudit(...)

    Returns:
        AuditResult | None — 결과.
    """
    df = extractAnnual(stockCode, "auditOpinion", quarterNum=4, baseDf=baseDf)
    if df is None:
        return None

    # 한 접수본에 당기/전기/전전기 비교 행이 함께 온다. 결산일에서 만든
    # ``year`` 는 세 행에 같으므로 입력 순서가 아니라 당기 행과 최신 정정
    # 접수번호를 우선해 회계연도별 한 행을 고른다.
    if "bsns_year" in df.columns:
        df = df.with_columns(
            pl.col("bsns_year").cast(pl.Utf8).str.contains("당기").fill_null(False).alias("_isCurrent")
        )
    else:
        df = df.with_columns(pl.lit(False).alias("_isCurrent"))
    sortCols = ["year", "_isCurrent"]
    if "rcept_no" in df.columns:
        sortCols.append("rcept_no")
    yearly = df.sort(sortCols).unique(["year"], keep="last").sort("year")
    years = yearly["year"].to_list()
    opinions: list[Optional[str]] = []
    auditors: list[Optional[str]] = []
    rceptNos: list[Optional[str]] = []

    for row in yearly.iter_rows(named=True):
        opinions.append(row.get("adt_opinion"))
        auditors.append(row.get("adtor"))
        rceptNos.append(row.get("rcept_no"))

    return AuditResult(
        years=years,
        opinions=opinions,
        auditors=auditors,
        df=df.drop("_isCurrent"),
        rceptNos=rceptNos,
    )
