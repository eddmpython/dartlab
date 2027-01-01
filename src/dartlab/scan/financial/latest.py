"""회사별 재무 금액. 최신 금액(최근 12개월과 최신 기말)과 사업연도별 연간 금액을 만든다."""

from __future__ import annotations

from functools import lru_cache

import polars as pl

from dartlab.scan.io.accounts import (
    CA_IDS,
    CA_NMS,
    CL_IDS,
    CL_NMS,
    EQ_IDS,
    EQ_NMS,
    EQ_OWNERS_IDS,
    EQ_OWNERS_NMS,
    FINCF_IDS,
    FINCF_NMS,
    ICF_IDS,
    ICF_NMS,
    LIABILITY_IDS,
    LIABILITY_NMS,
    NI_IDS,
    NI_NMS,
    NI_OWNERS_IDS,
    NI_OWNERS_NMS,
    OCF_IDS,
    OCF_NMS,
    OP_IDS,
    OP_NMS,
    REVENUE_IDS,
    REVENUE_NMS,
    TA_IDS,
    TA_NMS,
    annualAccountValues,
    coveredPeriods,
    latestAccountValues,
)
from dartlab.scan.io.parquet import _ensureScanData, financeAccountRows, financeScanPath

_ACCOUNTS = {
    "revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"}),
    "operatingIncome": (OP_IDS, OP_NMS, {"IS", "CIS"}),
    "netIncome": (NI_IDS, NI_NMS, {"IS", "CIS"}),
    "ownersNetIncome": (NI_OWNERS_IDS, NI_OWNERS_NMS, {"IS", "CIS"}),
    "operatingCashflow": (OCF_IDS, OCF_NMS, {"CF"}),
    "investingCashflow": (ICF_IDS, ICF_NMS, {"CF"}),
    "financingCashflow": (FINCF_IDS, FINCF_NMS, {"CF"}),
    "assets": (TA_IDS, TA_NMS, {"BS"}),
    "currentAssets": (CA_IDS, CA_NMS, {"BS"}),
    "liabilities": (LIABILITY_IDS, LIABILITY_NMS, {"BS"}),
    "currentLiabilities": (CL_IDS, CL_NMS, {"BS"}),
    "equity": (EQ_IDS, EQ_NMS, {"BS"}),
    "ownersEquity": (EQ_OWNERS_IDS, EQ_OWNERS_NMS, {"BS"}),
}
_ANNUAL_ACCOUNTS = {name: _ACCOUNTS[name] for name in ("revenue", "operatingIncome", "netIncome", "assets")}


def scanLatestFinancials() -> pl.DataFrame:
    """전종목의 최근 12개월 손익·현금흐름과 최신 기말 잔액을 회사당 한 행으로 반환한다.

    터미널의 PER, PBR, PSR, 적정가, 신용 등급과 산업지도의 매출이 이 금액을 사용한다.

    Returns:
        ``stockCode``, ``currency``, ``asOf`` (예: ``"2026Q3"``) 와 금액 열. 금액은 공시 통화의 기본 단위이고 27개
        회사는 원화가 아니다. 공시되지 않은 항목과 12개월을 계산할 수 없는 항목은 ``None`` 이다.

    Raises:
        ScanDataError: finance prebuild나 원본 파일이 손상됐거나 필수 열이 없는 경우.

    Example:
        >>> scanLatestFinancials().filter(pl.col("stockCode") == "000660")["revenue"].item()  # doctest: +SKIP
        269344000000000.0
    """
    values = latestAccountValues(financeAccountRows(_ACCOUNTS), _ACCOUNTS)
    # 총계를 0으로 제출한 보고서가 있다(사조동아원 2026년 3분기).
    return values.with_columns(pl.when(pl.col("assets", "liabilities") != 0).then(pl.col("assets", "liabilities")))


def scanAnnualFinancials() -> pl.DataFrame:
    """전종목의 사업연도별 연간 금액을 회사와 연도마다 한 행으로 반환한다.

    산업 집계와 기업 상세의 연도별 매출이 이 금액을 사용한다. 재무 파일이 갱신되면 다시 계산한다.

    Returns:
        ``stockCode``, ``currency``, ``year`` (예: ``2025``), ``revenue``, ``operatingIncome``, ``netIncome``, ``assets``.
        절반 이상의 회사가 사업보고서를 공시한 연도만 포함한다.

    Raises:
        ScanDataError: finance prebuild나 원본 파일이 손상됐거나 필수 열이 없는 경우.

    Example:
        >>> scanAnnualFinancials().filter(pl.col("stockCode") == "000660")["year"].max()  # doctest: +SKIP
        2025
    """
    path = financeScanPath(_ensureScanData())
    return _annualFinancials(path.stat().st_mtime if path.exists() else None)


@lru_cache(maxsize=1)
def _annualFinancials(_stamp: float | None) -> pl.DataFrame:
    """재무 파일의 수정 시각마다 한 번 계산한다."""
    annual = annualAccountValues(financeAccountRows(_ANNUAL_ACCOUNTS), _ANNUAL_ACCOUNTS)
    years = coveredPeriods(annual.drop_nulls("assets")["year"], annual.height)
    return annual.filter(pl.col("year").is_in(years))
