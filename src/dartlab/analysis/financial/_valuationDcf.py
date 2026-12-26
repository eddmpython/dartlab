"""valuation.py DCF cluster — calcDcf · calcDdm · calcRelativeValuation · calcSensitivity."""

from __future__ import annotations

from typing import Any

from dartlab.analysis.financial._valuationInputs import (
    _fetchPriceContext,
    _getSectorParams,
    _getSeriesAndShares,
    _historicalValuationBlock,
)
from dartlab.core.memory import memoizedCalc


class _FcffPath(list):
    """같은 추정재무제표에서 얻은 연도별 FCFF와 산출 근거."""

    def __init__(self, years: list[dict]):
        self.years = years
        for offset, year in enumerate(sorted(years, key=lambda row: row["yearOffset"]), 1):
            if self and year["yearOffset"] == offset - 1:
                self[-1] = None
                break
            if year["yearOffset"] != offset:
                # 중복 또는 누락된 연도를 앞당기거나 연장하지 않는다.
                self.append(None)
                break
            self.append(year.get("fcff"))


def _proformaFcf(company: Any, basePeriod: str | None) -> list[float | None] | None:
    """이자 차감 후 FCF와 구별한 기업 잉여현금흐름을 연도 순으로 전달한다."""
    try:
        from dartlab.analysis.financial.forecastCalcs import calcProFormaHighlights

        pf = calcProFormaHighlights(company, basePeriod=basePeriod)
        if not pf or not pf.get("years"):
            return None
    except (ImportError, AttributeError, ValueError, TypeError, KeyError):
        return None
    if any(type(year.get("yearOffset")) is not int for year in pf["years"]):
        return [None]
    return _FcffPath(pf["years"])


def _dcfInputs(company: Any, basePeriod: str | None, projectionYears: int, overrides: dict) -> tuple:
    """단일 평가와 민감도가 같은 공시·전망·할인율을 사용하도록 한 번에 읽는다."""
    from dartlab.analysis.financial.companyWacc import resolveCompanyWacc
    from dartlab.synth.overrides import applyOverride

    series, shares, currency = _getSeriesAndShares(company)
    sp = _getSectorParams(company)
    price = _fetchPriceContext(company)
    resolved = resolveCompanyWacc(company)
    wacc = applyOverride(resolved["wacc"] if resolved else None, "wacc", overrides)
    forecast = _proformaFcf(company, basePeriod)
    sharesInput = getattr(series, "sharesInput", None)
    if hasattr(series, "sharesInput") and currency == "KRW" and not (sharesInput or {}).get("method"):
        # 시가총액 역산이나 자기주식 포함 여부가 불분명한 발행주식 수로 나누지 않는다.
        shares = None
    kwargs = {
        "shares": shares,
        "sectorParams": sp,
        "currentPrice": price.get("currentPrice") if price else None,
        "currency": currency,
        "discountRate": wacc,
        "proformaFCF": forecast,
        "projectionYears": projectionYears,
    }
    source = "company.sectorParams" if sp is not None else "dcf.default"
    basis = {
        "basePeriod": basePeriod,
        **getattr(series, "valuationBasis", {}),
        "flowPeriods": getattr(series, "flowPeriods", []),
        "flowEvidence": getattr(series, "flowEvidence", {}),
        "sharesInput": sharesInput,
        "sharesSource": (sharesInput or {}).get("source"),
        "sectorLabel": getattr(sp, "label", None),
        "sectorParamsSource": source,
        "waccSource": "override" if "wacc" in overrides else ("companyWacc" if resolved else source),
        "waccEvidence": {
            "wacc": wacc,
            "marketCap": (resolved or {}).get("marketCap"),
            "beta": (resolved or {}).get("beta"),
            "betaSource": (resolved or {}).get("betaSource"),
            "betaR2": (resolved or {}).get("betaR2"),
            "regressionBeta": (resolved or {}).get("regressionBeta"),
            "equityWeight": (resolved or {}).get("equity_weight"),
            "totalDebt": (resolved or {}).get("total_debt"),
            "debtSource": (resolved or {}).get("debtSource"),
            "equityValueUnknown": (resolved or {}).get("equityValueUnknown"),
            "priceSource": (price or {}).get("priceSource"),
            "fetchedAt": (price or {}).get("fetchedAt"),
            "isStale": (price or {}).get("isStale"),
        },
        "terminalGrowthSource": "override" if "terminalGrowth" in overrides else source,
        "forecast": getattr(forecast, "years", []),
    }
    return series, kwargs, basis


@memoizedCalc
def calcDcf(
    company: Any,
    *,
    basePeriod: str | None = None,
    overrides: dict | None = None,
    projectionYears: int = 5,
) -> dict | None:
    """DCF (현금흐름 할인) 밸류에이션.

    Parameters
    ----------
    overrides : dict | None
        AI/사용자 가정 override. wacc, terminalGrowth 모두 퍼센트 단위.
    projectionYears : int
        전망 연수. 기본 5년.

    Returns
    -------
    dict
        perShareValue : float — 주당 적정가 (원)
        enterpriseValue : float — 기업가치 (원)
        equityValue : float — 자기자본가치 (원)
        discountRate : float — 할인율 (%)
        growthRateInitial : float — 초기 성장률 (%)
        terminalGrowth : float — 영구성장률 (%)
        marginOfSafety : float — 안전마진 (%)
        fcfProjections : list — FCF 예측 시계열 (원)
        fcfHistorical : list — FCF 과거 시계열 (원)
        exitMultipleTv : float — 출구배수 기반 터미널가치 (원)
        exitMultipleEv : float — 출구배수 기반 기업가치 (원)
        exitMultiplePerShare : float — 출구배수 기반 주당가치 (원)
        assumptions : dict — 가정 파라미터
        warnings : list[str] — 경고 메시지
        currentPrice : float | None — 현재 주가 (원)
        currency : str — 통화 (KRW | USD)
        overrideApplied : dict | None — 적용된 override (있으면)

    Capabilities:
        - 5 년 FCF projection + 영구가치 (terminal) → DCF intrinsic value
        - overrides 로 WACC/terminalGrowth 가정 변경 가능

    Guide:
        전망의 현금흐름 귀속과 할인율 산출 근거를 함께 확인한다.

    When:
        Valuation + AI DCF 답변.

    How:
        ``dcfValuation`` 위임 → overrides 적용 → 결과 dict.

    Requires:
        IS/CF 시계열 + WACC 추정.

    Raises:
        없음.

    Example:
        >>> calcDcf(company)["perShareValue"]
        82000

    See Also:
        - calcDdm : 배당 기반
        - calcRelativeValuation : 상대

    AIContext:
        개별 DCF의 주당 가치와 적용 가정을 함께 제공한다. 종합 적정가 판정은 dFV를 사용한다.
    """
    historicalBlock = _historicalValuationBlock(basePeriod, "dcf")
    if historicalBlock is not None:
        return historicalBlock

    from dartlab.analysis.valuation.dcf import dcfValuation

    ov = overrides or {}
    series, kwargs, basis = _dcfInputs(company, basePeriod, projectionYears, ov)
    result = dcfValuation(series, terminalGrowth=ov.get("terminalGrowth"), **kwargs)
    out: dict[str, Any] = {
        "basis": {**basis, **result.basis},
        "status": result.status,
        "blockedReason": result.blockedReason,
        "terminalValue": result.terminalValue,
        "perShareValue": result.perShareValue,
        "enterpriseValue": result.enterpriseValue,
        "equityValue": result.equityValue,
        "discountRate": result.discountRate,
        "growthRateInitial": result.growthRateInitial,
        "terminalGrowth": result.terminalGrowth,
        "marginOfSafety": result.marginOfSafety,
        "fcfProjections": result.fcfProjections,
        "fcfHistorical": result.fcfHistorical,
        "exitMultipleTv": result.exitMultipleTv,
        "exitMultipleEv": result.exitMultipleEv,
        "exitMultiplePerShare": result.exitMultiplePerShare,
        "assumptions": result.assumptions,
        "warnings": result.warnings,
        "currentPrice": kwargs["currentPrice"],
        "currency": kwargs["currency"],
    }
    if ov:
        out["overrideApplied"] = {k: v for k, v in ov.items() if k in ("wacc", "terminalGrowth")}
    return out


@memoizedCalc
def calcDdm(company: Any, *, basePeriod: str | None = None) -> dict | None:
    """DDM (배당 할인) 밸류에이션.

    calcDividendPolicy의 연간 배당 데이터를 우선 사용하여
    분기 CF 합산 오류를 방지한다.

    Returns
    -------
    dict
        intrinsicValue : float — 주당 내재가치 (원)
        dividendPerShare : float — 주당배당금 (원)
        dividendYield : float — 배당수익률 (%)
        payoutRatio : float — 배당성향 (%)
        dividendGrowth : float — 배당 성장률 (%)
        modelUsed : str — 사용 모델 ("Gordon" | "H-Model" | "N/A")
        discountRate : float — 할인율 (%)
        warnings : list[str] — 경고 메시지
        currentPrice : float | None — 현재 주가 (원)
        currency : str — 통화 (KRW | USD)

    Capabilities:
        - Gordon / H-Model 자동 선택 + dividend growth + discount rate → 주당 내재가치
        - calcDividendPolicy 연간 배당 사용 (분기 합산 오류 회피)

    Guide:
        배당주 (payout > 30% 안정) 한정 적용. 무배당/저배당은 calcDcf 사용.

    When:
        DDM valuation + AI 배당주 평가 답변.

    How:
        capitalAllocation.calcDividendPolicy → annual DPS → ddmValuation 모델 호출.

    Requires:
        배당 시계열 + WACC.

    Raises:
        없음.

    Example:
        >>> calcDdm(company)["intrinsicValue"]
        76000

    See Also:
        - calcDcf : FCF 기반
        - capitalAllocation.calcDividendPolicy : 입력

    AIContext:
        "DDM 적정가" 답변 시 intrinsicValue + modelUsed 인용.
    """
    historicalBlock = _historicalValuationBlock(basePeriod, "ddm")
    if historicalBlock is not None:
        return historicalBlock

    from dartlab.analysis.financial.capitalAllocation import calcDividendPolicy
    from dartlab.analysis.valuation.dcf import ddmValuation

    series, shares, currency = _getSeriesAndShares(company)
    sp = _getSectorParams(company)
    price = _fetchPriceContext(company)
    currentPrice = price["currentPrice"] if price else None

    annualDivs: list[float] | None = None
    try:
        stockCode = getattr(company, "stockCode", None)
        divResult = None
        if divResult and divResult.dps:
            validDps = [d for d in divResult.dps if d is not None and d > 0]
            if validDps and shares and shares > 0:
                annualDivs = [dps * shares for dps in validDps]
    except (ImportError, ValueError, KeyError, AttributeError, RuntimeError, OSError):
        pass

    if not annualDivs:
        divPolicy = calcDividendPolicy(company, basePeriod=basePeriod)
        if divPolicy and divPolicy.get("history"):
            hist = divPolicy["history"]
            minDiv = shares * 100 if shares and shares > 0 else 1e9
            annualDivs = [
                h["dividendsPaid"] for h in reversed(hist) if h.get("dividendsPaid") and h["dividendsPaid"] > minDiv
            ]

    # 배당 할인율은 자기자본비용이다. 예전에는 업종 할인율(반도체 13%)을 그대로 써서
    # DCF 와 다른 할인율로 같은 회사를 평가했다.
    from dartlab.analysis.financial.companyWacc import resolveCompanyWacc

    resolved = resolveCompanyWacc(company)
    result = ddmValuation(
        series,
        shares=shares,
        sectorParams=sp,
        currentPrice=currentPrice,
        discountRate=resolved["ke"] if resolved else None,
        annualDividends=annualDivs,
    )
    if result.modelUsed == "N/A" and not result.warnings:
        return None

    return {
        "intrinsicValue": result.intrinsicValue,
        "dividendPerShare": result.dividendPerShare,
        "dividendYield": result.dividendYield,
        "payoutRatio": result.payoutRatio,
        "dividendGrowth": result.dividendGrowth,
        "modelUsed": result.modelUsed,
        "discountRate": result.discountRate,
        "warnings": result.warnings,
        "currentPrice": currentPrice,
        "currency": currency,
    }


@memoizedCalc
def calcRelativeValuation(company: Any, *, basePeriod: str | None = None) -> dict | None:
    """상대가치 (PER/PBR/EV-EBITDA/PSR/PEG) 밸류에이션.

    Returns
    -------
    dict
        sectorMultiples : dict — 업종 평균 멀티플 (PER, PBR 등) (배수)
        currentMultiples : dict — 현재 멀티플 (배수)
        impliedValues : dict — 멀티플별 내재가치 (원)
        premiumDiscount : dict — 업종 대비 할인/프리미엄 (%)
        consensusValue : float — 합의 적정가 (원)
        warnings : list[str] — 경고 메시지
        currentPrice : float | None — 현재 주가 (원)
        currency : str — 통화 (KRW | USD)

    Capabilities:
        - PER/PBR/EV-EBITDA/PSR/PEG 5 멀티플 동시 → 업종 대비 premium/discount + consensus
        - 멀티플별 implied value 산출

    Guide:
        업종 대비 -30% 이상 discount = 저평가. consensusValue = 5 멀티플 평균.

    When:
        상대 valuation + AI 업종 대비 답변.

    How:
        sector multiples + 현재 멀티플 → implied per/pbr/etc. → consensus.

    Requires:
        sector params + 현재 가격.

    Raises:
        없음.

    Example:
        >>> calcRelativeValuation(company)["consensusValue"]
        72000

    See Also:
        - calcDcf : DCF
        - sector params

    AIContext:
        "업종 대비 valuation" 답변 시 premiumDiscount + consensusValue 인용.
    """
    historicalBlock = _historicalValuationBlock(basePeriod, "relative")
    if historicalBlock is not None:
        return historicalBlock

    from dartlab.analysis.valuation.dcf import relativeValuation

    series, shares, currency = _getSeriesAndShares(company)
    sp = _getSectorParams(company)
    price = _fetchPriceContext(company)
    marketCap = price["marketCap"] if price else None
    currentPrice = price["currentPrice"] if price else None

    result = relativeValuation(
        series,
        sectorParams=sp,
        marketCap=marketCap,
        shares=shares,
        currentPrice=currentPrice,
    )
    return {
        "sectorMultiples": result.sectorMultiples,
        "currentMultiples": result.currentMultiples,
        "impliedValues": result.impliedValues,
        "premiumDiscount": result.premiumDiscount,
        "consensusValue": result.consensusValue,
        "warnings": result.warnings,
        "currentPrice": currentPrice,
        "currency": currency,
    }


@memoizedCalc
def calcSensitivity(
    company: Any,
    *,
    basePeriod: str | None = None,
    waccValues: list[float] | None = None,
    growthValues: list[float] | None = None,
    projectionYears: int = 5,
) -> dict | None:
    """WACC x 영구성장률 민감도 그리드.

    Parameters
    ----------
    waccValues, growthValues : list[float] | None
        퍼센트 단위의 할인율과 영구성장률. 두 축의 순서와 길이를 유지한다.
    projectionYears : int
        전망 연수. 기본 5년.

    Returns
    -------
    dict
        grid : list[dict] (행·열 좌표, 할인율, 성장률, 주당가치, 제외 사유)
        baseWacc : float — 기준 WACC (%)
        baseTerminalGrowth : float — 기준 영구성장률 (%)
        baseValue : float — 기준 주가 (원)
        currentPrice : float | None — 현재 주가 (원)
        currency : str — 통화 (KRW | USD)

    Capabilities:
        - WACC × terminalGrowth 2D 그리드로 DCF 결과 sensitivity
        - 가정 변동 시 주가 범위 표시

    Guide:
        ±1%p 변동 grid → 가정 민감도 시각화. 셀 간격 큼 = high sensitivity.

    When:
        Valuation 가정 검증 + AI "가정 변하면" 답변.

    How:
        ``sensitivityAnalysis`` 위임 → grid 산출.

    Requires:
        DCF 기본 가정.

    Raises:
        없음.

    Example:
        >>> calcSensitivity(company)["baseValue"]
        82000

    See Also:
        - calcDcf : base case
        - sensitivityAnalysis

    AIContext:
        "가정 민감도" 답변 시 grid range 인용.
    """
    historicalBlock = _historicalValuationBlock(basePeriod, "sensitivity")
    if historicalBlock is not None:
        return historicalBlock

    from dartlab.analysis.valuation.dcf import sensitivityAnalysis

    series, kwargs, basis = _dcfInputs(company, basePeriod, projectionYears, {})
    result = sensitivityAnalysis(series, waccValues=waccValues, growthValues=growthValues, **kwargs)
    if result is None:
        return None

    return {
        "grid": result.grid,
        "basis": {**basis, **getattr(result, "basis", {})},
        "status": getattr(result, "status", "usable"),
        "blockedReason": getattr(result, "blockedReason", None),
        "baseWacc": result.baseWacc,
        "baseTerminalGrowth": result.baseTerminalGrowth,
        "baseValue": result.baseValue,
        "currentPrice": kwargs["currentPrice"],
        "currency": kwargs["currency"],
    }
