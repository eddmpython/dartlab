"""_valuationDeep 의 4 본체 함수 — calcPriceTarget · _classifyCompanyType · calcValuationSynthesis · calcValuationFlags."""

from __future__ import annotations

from typing import Any

from dartlab.analysis.financial._valuationDeepProxies import (
    _fetchPriceContext,
    _getSectorParams,
    _getSeriesAndShares,
    _resolveSectorKey,
    _rimCalc,
    calcDcf,
    calcDdm,
    calcNavValuation,
    calcRelativeValuation,
    calcResidualIncome,
    calcReverseImplied,
    computePriceTarget,
)
from dartlab.analysis.financial._valuationInputs import _historicalValuationBlock, _quarterlySeries
from dartlab.core.memory import memoizedCalc


@memoizedCalc
def calcPriceTarget(company: Any, *, basePeriod: str | None = None) -> dict | None:
    """거시 시나리오 분포 (5 시나리오 x pro-forma DCF + Monte Carlo). 적정가가 아니다.

    매출 성장률은 최근 3년 성장률(dFV 2단계 DCF 와 같은 -5%~25% 범위로 제한)에서 시작해 5년차에
    장기 성장률(기준 시나리오의 실질 GDP 성장률 + CPI)로 선형 수렴한다. 금융업이거나 모든 시나리오의
    주당 가치가 0 이하이면 분포를 내지 않고 status "blocked" 와 blockedReason 을 돌려준다.

    Returns
    -------
    dict
        weightedTarget : float | None. 시나리오 확률 가중 주당 가치 (원)
        percentiles : dict. Monte Carlo 백분위별 주당 가치 (원)
        expectedValue : float | None. Monte Carlo 평균 (원)
        upside : float | None. 현재가 대비 시나리오 가중값 차이 (%)
        probabilityAboveCurrent : float | None. Monte Carlo 값이 현재가를 넘는 비율 (%)
        signal : str | None. 제거 예정(0.15.0). 읽으면 경고가 나며 upside, percentiles 를 쓴다.
        confidence : str. 과거 비율 신뢰도 ("high" | "medium" | "low" | "unavailable")
        scenarios : list[dict]. 시나리오별 상세 (name, probability, perShareValue(원), enterpriseValue(원))
        waccDetails : dict. WACC 상세
        warnings : list[str]. 경고 메시지
        currentPrice : float | None. 현재 주가 (원)
        currency : str. 통화 (KRW | USD)
        status : str. "usable" | "blocked"
        blockedReason : str | None. 분포를 내지 않은 이유

    Capabilities:
        - 5개 거시 시나리오(기준, 금리 인상, 중국 둔화, 반도체 불황, 경기침체) 확률 가중 + Monte Carlo
        - 성장률 수렴 경로와 waccDetails

    Guide:
        거시 충격에 주당 가치가 얼마나 흔들리는지 보는 보조 분포다. 적정가와 판정은 calcDFV 하나만 쓴다.

    When:
        Story 거시 시나리오 분포 블록.

    How:
        5 시나리오 pro-forma DCF + Monte Carlo distribution → 가중값 + 백분위.

    Requires:
        company 회계 + 현재 주가 + sector params.

    Raises:
        없음.

    Example:
        >>> calcPriceTarget(company)["scenarios"][0]["name"]
        'baseline'

    See Also:
        - calcDFV : 적정가와 판정
        - calcValuationSynthesis : dFV 판정과 삼각검증 근거

    AIContext:
        적정가나 목표 주가로 인용하지 않는다. 거시 시나리오별 주당 가치 차이만 인용한다.
    """
    historicalBlock = _historicalValuationBlock(basePeriod, "priceTarget")
    if historicalBlock is not None:
        return historicalBlock

    series, shares, currency = _getSeriesAndShares(company)
    if series is None:
        return None
    price = _fetchPriceContext(company)
    currentPrice = price["currentPrice"] if price else None
    marketCap = price["marketCap"] if price else None
    sectorKey = _resolveSectorKey(company)

    from dartlab.analysis.financial.companyWacc import resolveCompanyWacc

    resolved = resolveCompanyWacc(company)
    result = computePriceTarget(
        series,
        sectorKey=sectorKey,
        currentPrice=currentPrice,
        shares=shares,
        marketCap=marketCap,
        quarterlySeries=_quarterlySeries(company),
        wacc=resolved["wacc"] if resolved else None,
        waccDetails=resolved,
    )

    # 은행처럼 FCF 로 가치를 계산하지 않는 회사이거나 모든 시나리오의 주당 가치가 0 이하이면 분포를 내지
    # 않는다. 예전에는 DDM/RIM 값에 고정 배율(0.9, 0.85, 0.75)을 곱해 거시 시나리오처럼 보이게 했다.
    status = result.status
    blockedReason = result.blockedReason
    isFinancial = _classifyCompanyType(company, series)[0] == "financial"
    allZero = all(not s.per_share_value for s in result.scenarios) if result.scenarios else True
    if status == "usable" and (isFinancial or allZero):
        status = "blocked"
        blockedReason = (
            "금융업은 FCF로 가치를 계산하지 않아 거시 시나리오 분포를 내지 않습니다. 적정가는 dFV 판정을 봅니다."
            if isFinancial
            else "모든 거시 시나리오의 주당 가치가 0 이하라 분포를 내지 않습니다. 적정가는 dFV 판정을 봅니다."
        )
    from dartlab.analysis.valuation.types import withLabelNotice

    if status != "usable":
        blocked = {
            "weightedTarget": None,
            "percentiles": {},
            "expectedValue": None,
            "upside": None,
            "probabilityAboveCurrent": None,
            "signal": None,
            "confidence": "unavailable",
            "scenarios": [],
            "waccDetails": result.wacc_details,
            "warnings": result.warnings,
            "currentPrice": currentPrice,
            "currency": currency,
            "status": status,
            "blockedReason": blockedReason,
        }
        return withLabelNotice(blocked, "signal", alternative="upside, percentiles")

    scenarios = []
    for s in result.scenarios:
        scenarios.append(
            {
                "name": s.scenarioName,
                "probability": s.probability,
                "perShareValue": s.per_share_value,
                "enterpriseValue": s.enterprise_value,
            }
        )

    out = {
        "weightedTarget": result.weighted_target,
        "percentiles": result.percentiles,
        "expectedValue": result.expected_value,
        "upside": result.upsidePct,
        "probabilityAboveCurrent": result.probability_above_current,
        "signal": result.signal,
        "confidence": result.confidence,
        "scenarios": scenarios,
        "waccDetails": result.wacc_details,
        "warnings": result.warnings,
        "currentPrice": currentPrice,
        "currency": currency,
        "status": status,
        "blockedReason": None,
    }
    return withLabelNotice(out, "signal", alternative="upside, percentiles")


def _valuationSector(company) -> tuple[bool, bool, str]:
    sector = getattr(company, "sector", None)
    sectorStr = ""
    isFinancial = False
    if sector:
        sectorVal = getattr(sector, "sector", None)
        if sectorVal:
            sectorStr = sectorVal.value if hasattr(sectorVal, "value") else str(sectorVal)
            if sectorStr == "금융":
                isFinancial = True

    # 지주사 판별 (금융보다 우선 — 한진칼 같은 금융 분류 지주사 대응)
    igVal = getattr(sector, "industryGroup", None) if sector else None
    igStr = igVal.name if igVal and hasattr(igVal, "name") else str(igVal or "")
    corpName = getattr(company, "corpName", "")
    _holdingCodes = {"034730", "003550", "028260", "005490", "180640"}  # SK, LG, 삼성물산, POSCO홀딩스, 한진칼
    stockCode = getattr(company, "stockCode", "")
    # 금융지주(신한지주, KB금융 등)는 financial이지 holding이 아님
    isFinancialHolding = isFinancial and ("지주" in corpName or "금융" in corpName)
    isHolding = not isFinancialHolding and (
        "HOLDING" in igStr.upper()
        or "지주" in corpName
        or "지주" in sectorStr
        or "홀딩스" in corpName
        or stockCode in _holdingCodes
    )
    return isHolding, isFinancial, igStr


def _classifyCompanyType(company: Any, series: dict) -> tuple[str, dict[str, float]]:
    """기업 특성 분류 -> 최적 모델 가중치 반환 (CFA 프레임워크 기반).

    Returns:
        (companyType, weights) where companyType is one of:
        "financial", "growth", "cyclical", "dividend", "general"
    """
    from dartlab.core.utils.extract import getAnnualValues, getRevenueGrowth3Y

    isHolding, isFinancial, igStr = _valuationSector(company)
    if isHolding:
        # 지주사: DCF(연결 기반) 과대평가 위험 → 상대가치/RIM 우선, DCF 대폭 축소
        return "holding", {"DCF": 0.05, "DDM": 0.10, "상대가치": 0.15, "RIM": 0.30, "NAV": 0.40}

    if isFinancial:
        # 금융업: FCF 무의미, RIM/DDM 우선, DCF 제외
        return "financial", {"DCF": 0.0, "DDM": 0.35, "상대가치": 0.30, "RIM": 0.35}

    # ── 사이클 업종 사전 판별 (섹터 기반 — CAGR/CV보다 우선) ──
    _cyclicalIg = {
        "SEMICONDUCTOR",
        "CHEMICAL",
        "METALS",
        "SHIPBUILDING",
        "TRANSPORTATION",
        "OIL_GAS",
        "ENERGY_EQUIP",
        "CONSTRUCTION_MATERIALS",
        "CAPITAL_GOODS",
        "AUTO",
        "DISPLAY",
        "AIRLINE",
    }
    # NI CV가 높아도 사이클 기업이 아닌 업종 → cyclical 제외
    _stableIg = {
        "TELECOM",
        "UTILITIES",
        "GAS_UTILITY",
        "ELECTRIC",
        "SOFTWARE",
        "IT_SERVICE",
        "INTERNET",
        "MEDIA_ENTERTAINMENT",
        "MEDIA",
        "GAME",
    }

    isCyclicalSector = igStr.upper() in _cyclicalIg
    isStableSector = igStr.upper() in _stableIg

    # 유틸리티: 규제기업으로 CAPEX 극대, FCF 만성 적자 → DCF 부적합, DDM/RIM 우선
    if igStr.upper() in ("UTILITIES", "GAS_UTILITY", "ELECTRIC"):
        return "utility", {"DCF": 0.10, "DDM": 0.35, "상대가치": 0.15, "RIM": 0.40}
    # 수주잔고 기반 업종: DCF가 과거 적자를 외삽하므로 가중 축소, RIM/상대가치 우선
    _backlogIg = {"SHIPBUILDING", "CONSTRUCTION", "CONSTRUCTION_MATERIALS"}
    isBacklogSector = igStr.upper() in _backlogIg

    if isBacklogSector:
        return "backlog_cyclical", {"DCF": 0.15, "DDM": 0.05, "상대가치": 0.45, "RIM": 0.35}

    # 바이오/제약: FCF 적자 빈번, DCF 부적합. PSR/PBR 기반 상대가치 + RIM 우선
    if igStr.upper() in ("PHARMA_BIO", "HEALTHCARE_EQUIP"):
        return "pharma_bio", {"DCF": 0.10, "DDM": 0.05, "상대가치": 0.50, "RIM": 0.35}

    if isCyclicalSector:
        return "cyclical", {"DCF": 0.25, "DDM": 0.10, "상대가치": 0.40, "RIM": 0.25}

    # 성장주 판별: 매출 3Y CAGR > 15% (사이클 업종은 위에서 이미 처리)
    revCagr = getRevenueGrowth3Y(series)
    if revCagr is not None and revCagr > 15:
        return "growth", {"DCF": 0.45, "DDM": 0.05, "상대가치": 0.25, "RIM": 0.25}

    # 순환주 판별 (통계 기반): NI CV > 0.5이고 안정 업종이 아닌 경우
    niVals = getAnnualValues(series, "IS", "net_profit")
    if niVals and len(niVals) >= 4 and not isStableSector:
        validNi = [v for v in niVals[-5:] if v is not None and v > 0]
        if len(validNi) >= 3:
            mean = sum(validNi) / len(validNi)
            if mean > 0:
                var = sum((v - mean) ** 2 for v in validNi) / len(validNi)
                cv = (var**0.5) / mean
                if cv > 0.5:
                    return "cyclical", {"DCF": 0.25, "DDM": 0.10, "상대가치": 0.40, "RIM": 0.25}

    # 배당주: 안정적 배당 (DDM 가중 높임)
    divVals = getAnnualValues(series, "CF", "dividends_paid")
    if divVals and len(divVals) >= 3:
        recentDivs = [abs(v) for v in divVals[-3:] if v is not None and v != 0]
        if len(recentDivs) >= 3:
            return "dividend", {"DCF": 0.25, "DDM": 0.30, "상대가치": 0.25, "RIM": 0.20}

    # 일반
    return "general", {"DCF": 0.35, "DDM": 0.15, "상대가치": 0.25, "RIM": 0.25}


@memoizedCalc
def _calcModelValues(company: Any, *, basePeriod: str | None = None) -> dict | None:
    """dFV 삼각검증에 쓰는 모델별 주당 가치를 모은다.

    DCF 는 calcDcf, DDM 은 calcDdm, 상대가치는 calcRelativeValuation, RIM 은 calcResidualIncome 의
    값을 그대로 쓴다. 예전에는 calcValuationSynthesis 가 fullValuation 으로 DCF 와 상대가치를 따로
    계산해 dFV 에 넘겨서, 보고서의 DCF 블록과 dFV 삼각검증의 DCF 값이 서로 달랐다.
    수주잔고 업종은 Forward PBR, 지주사는 NAV 를 더한다. 현재가의 2% 이하나 10배 이상인 값은
    모델 고장으로 보고 뺀다.

    Returns:
        None (기간 차단, 시계열 없음) 또는 dict:
            estimates (list[dict]): method, value(원), weight
            companyType (str), modelWeights (dict), currentPrice (float | None), currency (str)
    """
    if basePeriod is not None:
        return None

    series, shares, currency = _getSeriesAndShares(company)
    if series is None:
        return None

    price = _fetchPriceContext(company)
    currentPrice = price["currentPrice"] if price else None
    companyType, weights = _classifyCompanyType(company, series)

    _minVal = currentPrice * 0.02 if currentPrice and currentPrice > 0 else 0
    _maxVal = currentPrice * 10 if currentPrice and currentPrice > 0 else float("inf")

    def _inRange(v: float | None) -> bool:
        """주당 가치가 현재가 대비 2%~10배 안인지 본다."""
        return v is not None and _minVal < v < _maxVal

    estimates: list[dict] = []

    def _add(method: str, value: float | None, weight: float) -> None:
        if value is not None and _inRange(value):
            estimates.append({"method": method, "value": float(value), "weight": weight})

    dcf = calcDcf(company)
    _add("DCF", dcf.get("perShareValue") if dcf else None, weights.get("DCF", 0))
    ddm = calcDdm(company)
    _add("DDM", ddm.get("intrinsicValue") if ddm else None, weights.get("DDM", 0))
    rel = calcRelativeValuation(company)
    _add("상대가치", rel.get("consensusValue") if rel else None, weights.get("상대가치", 0))
    rim = calcResidualIncome(company)
    _add("RIM", rim.get("intrinsicValue") if rim else None, weights.get("RIM", 0))

    # 수주잔고 업종(조선, 건설): Forward BPS × Target PBR
    if companyType == "backlog_cyclical":
        from dartlab.analysis.valuation._parentBasis import parentEquityLatest, parentProfitValues

        # BPS 와 ROE 는 지배주주 자본과 지배주주 순이익으로 계산한다.
        eq = parentEquityLatest(series)
        if eq and shares and shares > 0:
            bps = eq / shares
            # 2년 후 Forward BPS = 현재 BPS × (1 + ROE추정)^2
            # ROE 추정: 최근 양수 ROE 또는 섹터 평균 8%
            niVals = parentProfitValues(series)
            recentNi = [v for v in (niVals[-3:] if niVals else []) if v is not None and v > 0]
            roe = recentNi[-1] / eq * 100 if recentNi and eq > 0 else 8.0
            roe = min(max(roe, 3.0), 25.0)
            # Target PBR: 조선 사이클 상단 2.0~4.0, 평균 3.0
            _add("Forward PBR", bps * (1 + roe / 100) ** 2 * 3.0, weights.get("상대가치", 0.45))

    # 지주사: 자회사 시총 합산 NAV
    if companyType == "holding":
        nav = calcNavValuation(company)
        _add("NAV", nav.get("navPerShare") if nav else None, weights.get("NAV", 0.40))

    return {
        "estimates": estimates,
        "companyType": companyType,
        "modelWeights": weights,
        "currentPrice": currentPrice,
        "currency": currency,
    }


@memoizedCalc
def calcValuationSynthesis(company: Any, *, basePeriod: str | None = None) -> dict | None:
    """dFV 결과로 만든 적정가 판정과 범위.

    적정가는 calcDFV 하나다. 이 함수는 dFV 가 낸 범위와 판단 보류 여부로 판정만 만들고,
    dFV 가 비교한 모델별 주당 가치는 범위의 근거로 싣는다.

    Returns
    -------
    dict
        fairValueRange : tuple[float, float] | None. dFV 적정가 범위 (원), calcDFV 의 fairValueRange.
        verdict : str. 판정 ("저평가" | "적정" | "고평가" | "판단 보류" | "판단불가")
        holdReason : str | None. 판단 보류 이유 (verdict 가 "판단 보류" 일 때)
        currentPrice : float | None. 현재 주가 (원)
        estimates : list[dict]. dFV 가 비교한 모델별 주당 가치 (method, value(원), weight, role).
            role 은 "dFV"(대표 모델) 또는 "삼각검증". dFV 가 없으면 단일 모델 값(DCF, DDM, 상대가치, RIM).
        companyType : str. 기업 유형 ("financial" | "growth" | "cyclical" | "dividend" | "holding" | "general" 등)
        primaryModel : str | None. dFV 대표 모델
        weightedFairValue : float | None. dFV 적정가 (원). 이름은 호환을 위해 유지한다.
        modelWeights : dict[str, float]. 기업 유형별 모델 가중치 (참고)
        currency : str. 통화 (KRW | USD)
        reverseImplied : dict | None. 역내재성장률 (dFV 가 없을 때 보충)
        warnings : list[str]. 경고 메시지
        technicalContext : dict | None. 기술적 분석 컨텍스트 (verdict, score, rsi)

    Capabilities:
        - dFV 적정가 범위와 현재가 비교로 저평가/적정/고평가 판정
        - dFV 신뢰도가 low 이면 판정 대신 '판단 보류'와 이유

    Guide:
        현재가가 dFV 범위 아래면 저평가, 위면 고평가, 안이면 적정이다. 모델별 주당 가치는
        판정에 쓰지 않고 근거로만 보인다. 적정가 숫자는 calcDFV 의 dFV 하나만 인용한다.

    When:
        Valuation 종합 판정 + AI 적정가 답변.

    How:
        ``_calcModelValues`` (모델별 값) + ``calcDFV`` (적정가, 범위, 판단 보류) → 판정.

    Requires:
        회계 시계열 + sector params + 현재 주가.

    Raises:
        없음. 데이터가 없으면 None.

    Example:
        >>> calcValuationSynthesis(company)["verdict"]
        '판단 보류'

    See Also:
        - calcDFV : 적정가 정본
        - calcPriceTarget : 거시 시나리오 분포 (적정가 아님)
        - calcValuationFlags : 적정성 플래그

    AIContext:
        "이 종목 적정가" 답변은 calcDFV 의 dFV 와 범위를 인용하고, 이 함수의 verdict 와
        holdReason 을 함께 적는다. 판단 보류이면 숫자 하나 대신 범위와 이유를 적는다.
    """
    historicalBlock = _historicalValuationBlock(basePeriod, "valuationSynthesis")
    if historicalBlock is not None:
        return historicalBlock

    models = _calcModelValues(company)
    if models is None:
        return None

    from dartlab.analysis.valuation.dFV import calcDFV

    dfv = calcDFV(company) or {}
    price = _fetchPriceContext(company)
    companyType = models["companyType"]
    weights = models["modelWeights"]
    currency = models["currency"]
    currentPrice = dfv.get("currentPrice") or models["currentPrice"]

    estimates = list(models["estimates"])
    if dfv.get("dFV"):
        # 근거 표는 dFV 가 실제로 비교한 모델(대표 모델과 삼각검증 모델)만 싣는다. 범위가 이 값들로
        # 만들어지므로 표와 범위가 어긋나지 않는다. 금융사는 은행 초과수익 모델 하나다.
        from dartlab.analysis.valuation.types import modelLabel

        estimates = [
            {"method": modelLabel(dfv.get("primaryModel")), "value": float(dfv["dFV"]), "weight": 1.0, "role": "dFV"}
        ]
        for check in (dfv.get("triangulation") or {}).get("checks") or []:
            if (check.get("value") or 0) > 0:
                estimates.append(
                    {
                        "method": modelLabel(check.get("method")),
                        "value": float(check["value"]),
                        "weight": 0.0,
                        "role": "삼각검증",
                        "divergence": check.get("divergence"),
                    }
                )

    warnings: list[str] = []
    fairValueRange = None
    verdict = "판단불가"
    holdReason = None
    weightedFairValue = None
    if dfv.get("dFV"):
        weightedFairValue = float(dfv["dFV"])
        rng = dfv.get("fairValueRange") or {}
        low, high = rng.get("low"), rng.get("high")
        if low and high:
            fairValueRange = (float(low), float(high))
        if dfv.get("judgment") == "hold":
            verdict = "판단 보류"
            holdReason = dfv.get("holdReason")
        elif fairValueRange and currentPrice and currentPrice > 0:
            if currentPrice < fairValueRange[0]:
                verdict = "저평가"
            elif currentPrice > fairValueRange[1]:
                verdict = "고평가"
            else:
                verdict = "적정"
    elif dfv.get("blockedReason"):
        warnings.append(str(dfv["blockedReason"]))

    # 역내재성장률: dFV 가 없을 때 시장 기대 역산으로 보충
    reverseImplied = None
    if weightedFairValue is None:
        ri = calcReverseImplied(company, basePeriod=basePeriod)
        if ri:
            reverseImplied = {
                "impliedGrowthRate": ri.get("impliedGrowthRate"),
                "signal": ri.get("signal"),
            }

    if price and price.get("isStale"):
        warnings.append("주가 데이터가 최신이 아닐 수 있습니다 (stale cache)")

    # 모델 간 극단 괴리 경고
    if len(estimates) >= 2:
        vals = [e["value"] for e in estimates]
        maxVal, minVal = max(vals), min(vals)
        if minVal > 0 and maxVal / minVal > 10:
            warnings.append(f"모델별 주당 가치가 최대 {maxVal / minVal:.0f}배 차이 납니다")

    # 기술적 분석 컨텍스트 — review가 주입 (analysis ↛ quant: L2↔L2 금지)
    # valuation은 순수 재무 데이터만으로 가치 산출. 기술적 컨텍스트가 필요한 경우
    # story 레이어에서 calcTechnicalVerdict 결과를 주입한다.
    technicalContext = None

    return {
        "fairValueRange": fairValueRange,
        "verdict": verdict,
        "holdReason": holdReason,
        "currentPrice": currentPrice,
        "estimates": estimates,
        "companyType": companyType,
        "primaryModel": dfv.get("primaryModel"),
        "weightedFairValue": weightedFairValue,
        "modelWeights": weights,
        "currency": currency,
        "reverseImplied": reverseImplied,
        "warnings": warnings,
        "technicalContext": technicalContext,
    }


@memoizedCalc
def calcValuationFlags(company: Any, *, basePeriod: str | None = None) -> list[dict]:
    """가치평가 관련 플래그 집계.

    Returns
    -------
    list[dict]
        signal : str — 신호 유형 ("opportunity" | "warning" | "info")
        label : str — 플래그 설명 메시지

    Capabilities:
        - dFV 판정(calcValuationSynthesis 의 verdict)으로 저평가/고평가/판단 보류 플래그
        - DDM 적용 불가 안내

    Guide:
        story flag 박스의 valuation 영역 입력. 단일 모델(DCF 안전마진)로는 플래그를 내지 않는다.
        적정가는 dFV 하나이고, 모델 하나의 값으로 저평가를 말하면 dFV 판정과 어긋난다.

    When:
        Valuation 플래그 + AI 저평가/고평가 알림.

    How:
        calcDdm + calcValuationSynthesis 호출 → 판정 → 플래그 dict 누적.

    Requires:
        valuation sub-calc 가용.

    Raises:
        없음.

    Example:
        >>> calcValuationFlags(company)[0]["signal"]
        'opportunity'

    See Also:
        - calcValuationSynthesis : 가중 합성
        - calcPriceTarget : 시나리오

    AIContext:
        "valuation 경고/기회" 답변 시 signal=opportunity / warning 인용.
    """
    flags: list[dict] = []

    ddm = calcDdm(company, basePeriod=basePeriod)
    if ddm and ddm.get("modelUsed") == "N/A":
        flags.append({"signal": "info", "label": "DDM 적용 불가 (무배당/데이터 부족)"})

    synthesis = calcValuationSynthesis(company, basePeriod=basePeriod)
    if synthesis:
        verdict = synthesis.get("verdict", "")
        if verdict == "저평가":
            flags.append({"signal": "opportunity", "label": "dFV 판정: 저평가"})
        elif verdict == "고평가":
            flags.append({"signal": "warning", "label": "dFV 판정: 고평가"})
        elif verdict == "판단 보류":
            reason = synthesis.get("holdReason")
            flags.append({"signal": "info", "label": f"dFV 판정 보류: {reason}" if reason else "dFV 판정 보류"})

        # 기술적 분석 교차 플래그
        tc = synthesis.get("technicalContext")
        if tc and verdict:
            techVerdict = tc.get("verdict", "")
            rsi = tc.get("rsi", 50)
            if verdict == "저평가" and techVerdict == "약세" and rsi <= 30:
                flags.append(
                    {"signal": "opportunity", "label": "저평가 + 과매도(RSI 30↓). 주가가 적정가보다 낮고 하락 추세"}
                )
            elif verdict == "고평가" and techVerdict == "강세" and rsi >= 70:
                flags.append({"signal": "warning", "label": "고평가 + 과매수(RSI 70↑) — 과열 경고"})
            elif verdict == "저평가" and techVerdict == "강세":
                flags.append({"signal": "opportunity", "label": "저평가 + 기술적 강세 — 시장 재평가 진행 중"})

    return flags
