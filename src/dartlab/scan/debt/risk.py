"""이자보상배율(ICR) + 단기비중 교차 → 부채 위험등급."""

from __future__ import annotations

import polars as pl

from dartlab.providers.dart.finance.accounts import (
    CL_IDS,
    CL_NMS,
    FINANCE_COST_IDS,
    FINANCE_COST_NMS,
    INTEREST_IDS,
    INTEREST_NMS,
    OP_IDS,
    OP_NMS,
)
from dartlab.providers.dart.finance.periodAmounts import latestAccountValues
from dartlab.scan.io.parquet import financeAccountRows

_ICR_ACCOUNTS = {
    "operatingIncome": (OP_IDS, OP_NMS, {"IS", "CIS"}),
    "interest": (INTEREST_IDS, INTEREST_NMS, {"IS", "CIS"}),
    "financeCosts": (FINANCE_COST_IDS, FINANCE_COST_NMS, {"IS", "CIS"}),
    "currentLiabilities": (CL_IDS, CL_NMS, {"BS"}),
}


def _icr(rows: pl.DataFrame) -> dict[str, float]:
    """계정 행에서 회사별 최근 12개월 이자보상배율(배)을 계산한다.

    손익계산서에 이자비용을 표시한 회사는 이자비용으로 나누고, 표시하지 않은 회사는 외환·파생 손실이
    포함된 금융비용으로 나눈다. 유동부채를 구분하지 않는 은행·보험·증권·금융지주는 이자가 영업 원가이므로
    계산하지 않는다.
    """
    cost = pl.coalesce("interest", "financeCosts").abs()
    values = (
        latestAccountValues(rows, _ICR_ACCOUNTS)
        .filter(pl.col("operatingIncome").is_not_null() & pl.col("currentLiabilities").is_not_null() & (cost > 0))
        .select("stockCode", (pl.col("operatingIncome") / cost).round(2).alias("icr"))
    )
    return dict(values.iter_rows())


def scanIcr() -> dict[str, float]:
    """전종목 ICR (이자보상배율) 스캔.

    최근 12개월 영업이익을 같은 기간의 이자비용(표시하지 않은 회사는 금융비용)으로 나눈다.

    Returns
    -------
    dict[str, float]
        {종목코드: ICR(배)}. 이자비용 0 이거나 매칭 실패면 제외.

    Capabilities:
        - scanIcr: 최근 12개월 영업이익 / 이자비용 → ICR (배).
        - classifyRisk: ICR + 단기비중 + 단기채무합계 → 4 단계 위험등급 (안전/관찰/주의/고위험).

    AIContext:
        ``scanDebt`` 의 sub-scanner + classifier. AI agent 가 단독 호출하지 않음.

    Guide:
        - ICR < 1 = 영업이익으로 이자조차 못 갚는 상태 (고위험).
        - 단기비중 50 % 초과 = 리파이낸싱 리스크 신호.

    When:
        호출 컨텍스트 안에서.

    How:
        ``scanDebt`` 내부에서. scanIcr → finance 단면 추출. classifyRisk → 임계 분기 chain.

    Requires:
        - 로컬 ``data/dart/scan/finance.parquet`` (scanIcr 만)

    SeeAlso:
        - :func:`dartlab.scan.debt.scanDebt` — 본 함수들 통합 호출

    Raises
    ------
    polars.PolarsError
        scan finance.parquet 손상 시.

    Examples
    --------
    >>> from dartlab.scan.debt.risk import scanIcr
    >>> icrMap = scanIcr()
    >>> icrMap.get("005930")
    """
    return _icr(financeAccountRows(_ICR_ACCOUNTS))


def classifyRisk(
    icr: float | None,
    shortRatio: float | None,
    shortDebtTotal: float | None = None,
) -> str:
    """ICR x 단기비중 x 단기채무 → 위험등급.

    Parameters
    ----------
    icr : float | None
        이자보상배율 (배).
    shortRatio : float | None
        단기 부채 비중 (%, 단기/사채).
    shortDebtTotal : float | None, optional
        단기사채 + CP 합계 (백만원).

    Returns
    -------
    str
        위험등급. 다음 분기:

        - 고위험: (단기비중 >= 50% AND ICR < 1) OR (ICR < 1 AND 단기채무 존재)
        - 주의:   단기비중 >= 50% OR ICR < 1 OR 단기채무 존재
        - 관찰:   ICR < 3
        - 안전:   그 외
        - 자료부족: ICR 결측이고 단기 리파이낸싱 상향 신호도 관측되지 않음.
          자료 부재를 판정으로 바꾸지 않는다.

    Capabilities:
        - scanIcr: 최근 12개월 영업이익 / 이자비용 → ICR (배).
        - classifyRisk: ICR + 단기비중 + 단기채무합계 → 4 단계 위험등급 (안전/관찰/주의/고위험).

    AIContext:
        ``scanDebt`` 의 sub-scanner + classifier. AI agent 가 단독 호출하지 않음.

    Guide:
        - ICR < 1 = 영업이익으로 이자조차 못 갚는 상태 (고위험).
        - 단기비중 50 % 초과 = 리파이낸싱 리스크 신호.

    When:
        호출 컨텍스트 안에서.

    How:
        ``scanDebt`` 내부에서. scanIcr → finance 단면 추출. classifyRisk → 임계 분기 chain.

    Requires:
        - 로컬 ``data/dart/scan/finance.parquet`` (scanIcr 만)

    SeeAlso:
        - :func:`dartlab.scan.debt.scanDebt` — 본 함수들 통합 호출

    Raises
    ------
    없음 — 순수 분기 함수.

    Examples
    --------
    >>> from dartlab.scan.debt.risk import classifyRisk
    >>> classifyRisk(icr=0.5, shortRatio=60)
    '고위험'
    >>> classifyRisk(icr=5.0, shortRatio=10)
    '안전'
    """
    # 결측 단기비중은 상향 신호 판정에만 쓰이므로 "고비중 근거 없음"으로만 읽는다.
    # 이 대체는 위험을 낮추는 방향이 아니라 없는 위험을 만들지 않는 방향이다.
    sr = shortRatio if shortRatio is not None else 0
    hasShortDebt = shortDebtTotal is not None and shortDebtTotal > 0

    if icr is None:
        # 등급의 몸통인 ICR이 없으면 관측된 단기 리파이낸싱 사실로만 상향한다.
        # 예전에는 아무 신호가 없어도 "관찰"을 돌려줘 무자료가 실질 판정이 됐다.
        if sr >= 50 or hasShortDebt:
            return "주의"
        return "자료부족"
    if (sr >= 50 and icr < 1) or (icr < 1 and hasShortDebt):
        return "고위험"
    if sr >= 50 or icr < 1 or hasShortDebt:
        return "주의"
    if icr < 3:
        return "관찰"
    return "안전"
