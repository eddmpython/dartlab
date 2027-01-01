"""회사별 최신 재무 금액. 손익과 현금흐름은 최근 12개월, 잔액은 최신 기말이다."""

from __future__ import annotations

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
    latestAccountValues,
)
from dartlab.scan.io.parquet import financeAccountRows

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
    return latestAccountValues(financeAccountRows(_ACCOUNTS), _ACCOUNTS)
