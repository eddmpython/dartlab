"""회사 재무 metric 추출 — ai/tools 단일 SSOT.

여러 비교/대시보드 도구(peerCompareN · compileFinancialDashboard)가 공유하는
*유일한* 재무 추출 지점. 금액과 비율은 ``Company.panel("ratios")`` 와 같은 RatioResult 를
그대로 쓴다. 손익은 기준 분기까지의 12개월 금액, 잔액은 기준 분기말 금액이고 ROE 는
12개월 지배주주순이익을 기말 지배주주지분으로 나눈 값이다. KR(DART)·US(EDGAR) 모두 같은 경로다.

호출계약 SSOT: 새 도구가 재무를 추출할 때는 `panel("IS"/"BS")` 를 직접 부르지 말고
본 `companyMetrics` 를 재사용한다 (`tests/audit/aiToolsSingleExtraction.py` 강제).
"""

from __future__ import annotations

from typing import Any

import polars as pl

_RATIO_FIELDS = {
    "revenue": "revenueTTM",
    "operatingProfit": "operatingIncomeTTM",
    "netIncome": "netIncomeTTM",
    "ownersNetIncome": "ownersNetIncomeTTM",
    "totalAssets": "totalAssets",
    "totalEquity": "totalEquity",
    "ownersEquity": "ownersEquity",
    "totalLiabilities": "totalLiabilities",
    "debtRatio": "debtRatio",
    "roe": "roe",
}


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _latestQuarter(company: Any) -> str | None:
    """RatioResult 의 기준 분기."""
    built = company._buildFinanceSeries(freq="Q")
    return str(built[1][-1]).replace("-", "") if built and built[1] else None


def companyMetrics(company: Any) -> dict[str, Any]:
    """단일 Company → 비교용 metric dict.

    Args:
        company: Company 객체.

    Returns:
        손익 12개월 금액(revenue, operatingProfit, netIncome, ownersNetIncome), 기준 분기말 잔액, debtRatio,
        roe 와 기준 기간. ``sourcePeriods`` 는 손익(IS)과 잔액(BS)의 기준 분기이고 ``periodBasis`` 는 그 설명이다.

    Raises:
        없음. 재무를 읽지 못하면 값이 None 이다.

    Example:
        >>> companyMetrics(company)["periodBasis"]["IS"]  # doctest: +SKIP
        '2026Q3까지 12개월 금액'
    """
    if company is None:
        return {}
    ratios = _safe(lambda: company._finance.ratios)
    period = _safe(lambda: _latestQuarter(company)) if ratios is not None else None
    metrics: dict[str, Any] = {key: getattr(ratios, field, None) for key, field in _RATIO_FIELDS.items()}
    metrics["sourcePeriods"] = {"IS": period, "BS": period}
    metrics["periodBasis"] = {
        "IS": f"{period}까지 12개월 금액" if period else None,
        "BS": f"{period} 말 잔액" if period else None,
    }
    return metrics


def statementTable(company: Any, topic: str, *, scope: str = "consolidated", freq: str = "Q") -> pl.DataFrame | None:
    """동일한 finance owner의 select를 사용해 숫자 조회에서 원문 전체 pivot을 피한다."""
    selector = getattr(company, "select", None)
    if callable(selector):
        options = {"freq": freq} if freq != "Q" else {}
        result = selector(topic, scope=scope, strict=False, **options)
        return getattr(result, "df", None)
    return company.panel(topic)


__all__ = ["companyMetrics"]
