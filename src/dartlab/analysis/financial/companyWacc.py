"""회사 하나의 할인율 정본.

예전에는 DCF, 종합 가치평가, 목표가, RIM, DDM, ROIC, dFV 가 할인율을 각자 계산했다.
베타를 넣는 곳과 안 넣는 곳, 연간 시계열과 분기 시계열을 쓰는 곳이 섞여 삼성전자 하나에
8.8%, 10.4%, 12.1% 가 동시에 나왔다. 이 모듈이 회사마다 한 번 계산하고 모든 모델이 그
값을 받는다.

베타는 회귀 베타를 먼저 쓴다. 다음 경우에는 업종 베타(bottom-up, 없으면 업종 기본값)로
간다.

- 회귀 결정계수가 낮다(시장이 종목 변동을 거의 설명하지 못한다).
- 회귀 베타가 상한이나 하한에 걸려 잘렸다.
- 최근 4분기 순이익이 적자다(손익이 흔들리는 회사의 1년 회귀 베타는 안정적이지 않다).

자기자본비용에는 Rf + 0.5 × ERP 하한을 둔다.
"""

from __future__ import annotations

import logging
from typing import Any

from dartlab.analysis.financial._valuationInputs import (
    _fetchPriceContext,
    _getSectorParams,
    _getSeriesAndShares,
)
from dartlab.core.sourceErrors import isOptionalSourceError
from dartlab.core.utils.extract import getTTM

log = logging.getLogger(__name__)

BETA_MIN_R2 = 0.1
KE_FLOOR_BETA = 0.5
_CACHE_KEY = "_companyWacc_v1"
_NONE = "__NONE__"


def _regressionBetaStats(stockCode: str, currency: str) -> dict | None:
    """회귀 베타 통계. 시장 데이터를 못 읽으면 None."""
    if not stockCode:
        return None
    try:
        from dartlab.analysis.financial import proforma

        return proforma._fetchBetaStats(stockCode, currency)
    except (ImportError, OSError, RuntimeError):
        return None
    except Exception as exc:
        if isOptionalSourceError(exc):
            return None
        raise


def _rejectRegressionBeta(stats: dict | None, lossMaking: bool) -> str | None:
    """회귀 베타를 쓰지 않는 이유. 쓸 수 있으면 None."""
    if stats is None:
        return "회귀 베타를 계산하지 못했습니다"
    if stats.get("clipped"):
        return f"회귀 베타 {stats.get('rawBeta')} 가 범위를 벗어났습니다"
    r2 = stats.get("r2")
    if r2 is None or r2 < BETA_MIN_R2:
        return f"회귀 결정계수 {r2} 가 {BETA_MIN_R2} 미만입니다"
    if lossMaking:
        return "최근 4분기 순이익이 적자입니다"
    return None


def _countryCode(currency: str) -> str | None:
    """통화에서 국가 코드. 찾지 못하면 None."""
    try:
        from dartlab.synth.riskPremiums import resolveCountryCode

        return resolveCountryCode(currency=currency)
    except (ImportError, ValueError, TypeError):
        return None


def _compute(company: Any) -> dict | None:
    """캐시 없이 할인율을 계산한다."""
    series, _shares, currency = _getSeriesAndShares(company)
    if series is None:
        return None

    from dartlab.analysis.financial import proforma

    price = _fetchPriceContext(company)
    marketCap = price["marketCap"] if price else None
    stats = _regressionBetaStats(getattr(company, "stockCode", "") or "", currency)
    netIncome = getTTM(series, "IS", "net_profit") or getTTM(series, "IS", "net_income")
    rejected = _rejectRegressionBeta(stats, netIncome is not None and netIncome < 0)
    betaOverride = stats["beta"] if stats and rejected is None else None

    wacc, details = proforma.computeCompanyWacc(
        series,
        sectorParams=_getSectorParams(company),
        marketCap=marketCap,
        currency=currency,
        betaOverride=betaOverride,
        country=_countryCode(currency),
        bottomUpBeta=True,
        keFloorBeta=KE_FLOOR_BETA,
    )
    out: dict[str, Any] = dict(details)
    out["wacc"] = round(float(wacc), 2)
    if betaOverride is not None:
        out["betaSource"] = "regression"
    out["regressionBeta"] = stats.get("rawBeta") if stats else None
    out["betaR2"] = stats.get("r2") if stats else None
    out["regressionBetaRejected"] = rejected
    out["marketCap"] = marketCap
    return out


def resolveCompanyWacc(company: Any) -> dict | None:
    """회사 하나의 할인율. 모든 가치평가 모델이 이 값을 쓴다.

    Capabilities:
        - 회귀 베타 신뢰도(결정계수, 잘림, 적자)를 보고 회귀 베타와 업종 베타 가운데 하나를 쓴다.
        - 자기자본비용 하한(Rf + 0.5 × ERP)을 둔다.
        - 결과를 company 캐시에 두어 한 회사의 모든 모델이 같은 값을 받는다.

    AIContext:
        할인율을 인용할 때 wacc 와 betaSource, betaR2, keFloorApplied 를 함께 본다.

    Guide:
        DCF 와 목표가는 wacc, RIM 과 DDM 은 ke 를 쓴다.

    When:
        가치평가 모델이 할인율을 정할 때.

    How:
        `_getSeriesAndShares` 의 연간 시계열(마지막 열 TTM) + `_fetchBetaStats` +
        `computeCompanyWacc(keFloorBeta=0.5, bottomUpBeta=True)`.

    Requires:
        재무 시계열. 주가와 회귀 베타는 네트워크가 없으면 업종 값으로 대체한다.

    Raises:
        없음. 시계열이 없으면 None.

    Example:
        >>> resolveCompanyWacc(company)["wacc"]
        8.4

    SeeAlso:
        - computeCompanyWacc : 계산 본체
        - _estimateWacc : ROIC, dFV 가 쓰는 같은 값

    Returns
    -------
    dict | None
        wacc, ke, kd, kdSource, beta, betaSource, betaR2, regressionBeta,
        regressionBetaRejected, keFloor, keFloorApplied, rf, erp, tax_rate,
        equity_weight, debt_weight 등.
    """
    cache = getattr(company, "_cache", None)
    if cache is not None and _CACHE_KEY in cache:
        cached = cache[_CACHE_KEY]
        return None if cached == _NONE else dict(cached)

    try:
        result = _compute(company)
    except (ImportError, AttributeError, TypeError, ValueError) as exc:
        log.debug("회사 할인율 계산 실패: %s", exc)
        result = None

    if cache is not None:
        cache[_CACHE_KEY] = result if result is not None else _NONE
    return dict(result) if result is not None else None
