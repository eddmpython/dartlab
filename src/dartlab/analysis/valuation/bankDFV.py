"""은행/금융지주 전용 dFV. Damodaran Ch.21 Bank Excess Return 통합.

detection: c.sector.sector == "금융" 또는 industryGroup in {"은행","금융지주","증권","보험"}
"""

from __future__ import annotations

from typing import Any

from dartlab.analysis.valuation._valuationInputAccess import _getCurrentPriceLight
from dartlab.analysis.valuation.types import opinionFromUpside, withLabelNotice

_FINANCIAL_SECTOR_KEYWORDS = ("금융", "Financial", "FINANCIALS", "Bank")
_FINANCIAL_GROUP_KEYWORDS = (
    "은행",
    "금융지주",
    "증권",
    "보험",
    "신용카드",
    "BANK",
    "INSURANCE",
    "BROKERAGE",
    "Bank",
    "Insurance",
)


def isFinancialCompany(company: Any) -> bool:
    """sector/industryGroup 기반 금융업 검출 (Enum/str 모두 처리).

    Capabilities:
        - sector.sector 키워드 매칭 (금융/Financial/Bank 등)
        - industryGroup 키워드 (은행/금융지주/증권/보험/카드)
        - 종목명 fallback 매칭

    Parameters
    ----------
    company : Company
        판별 대상 기업.

    Returns
    -------
    bool
        금융업이면 True.

    Example:
        >>> isFinancialCompany(Company("055550"))  # 신한지주
        True

    Guide:
        calcDFV 가 본 함수로 금융업 분기 → calcBankDFV 로 dispatch.

    When:
        dFV 진입 시 금융업 분기 판정 단계.

    How:
        isFinancialCompany(company) 직접 호출.

    Requires:
        company.sector + (optional) industryGroup + corpName/name.

    Raises:
        없음. 누락 속성은 falsy 처리.

    See Also:
        - calcBankDFV : 본 함수 True 시 호출되는 금융업 dFV
        - calcDFV : 분기 진입점

    AIContext:
        금융업 분기 근거. 사용자 회사가 금융인지 설명 시 인용.
    """
    sector = getattr(company, "sector", None)
    if sector is None:
        return False
    sec_raw = getattr(sector, "sector", "")
    grp_raw = getattr(sector, "industryGroup", "")
    sec_str = str(sec_raw) if sec_raw is not None else ""
    grp_str = str(grp_raw) if grp_raw is not None else ""
    for kw in _FINANCIAL_SECTOR_KEYWORDS:
        if kw in sec_str:
            return True
    for kw in _FINANCIAL_GROUP_KEYWORDS:
        if kw in grp_str:
            return True
    # 종목명 fallback
    name = getattr(company, "corpName", "") or ""
    return any(kw in name for kw in ("금융", "은행", "증권", "보험", "카드"))


def calcBankDFV(company: Any, *, basePeriod: str | None = None, overrides: dict | None = None) -> dict | None:
    """은행 전용 dFV: Excess Return Model.

    Capabilities:
        - Book Equity + ROE + CoE → Damodaran Excess Return Model
        - calcDFV 호환 스키마 (dFV/scenarios/upside/opinion/confidence)
        - 한국 은행 평균 beta 0.95 + Damodaran ERP 기반 CoE

    Parameters
    ----------
    company : Company
        대상 금융업 회사.
    basePeriod : str, optional
        기준 기간 (미사용, BS 최신 자동).
    overrides : dict, optional
        countryCode/terminalGrowth 등 override.

    Returns
    -------
    dict (calcDFV 호환 스키마)
        dFV, scenarios, currentPrice, upside, opinion, confidence
        primaryModel : "bankExcessReturn"
        bankModel : detail dict (impliedPBR, excessReturn, ...)

    Example:
        >>> calcBankDFV(Company("055550"))
        {"dFV": 48000, "opinion": "보유", ...}

    Guide:
        Book Equity ≤ 0, 최근 4분기(TTM) 순이익 ≤ 0, 공시 주식수 없음이면 None.
        ROE 는 TTM 순이익 / 최근 분기 말 자본총계다. 주식수는 정기보고서의 발행주식 총수다.
        실패 이유는 `_bankDFVWithReason` 이 돌려주고 calcDFV 가 그 이유로 결과를 막는다.

    When:
        isFinancialCompany True 인 회사의 dFV 계산 시점.

    How:
        calcBankDFV(company) 또는 overrides 로 가정 주입.

    Requires:
        company.select(BS, [자본총계]), select(IS, [당기순이익]) 가용 +
        bankValuation.calcBankExcessReturn + synth.overrides + riskPremiums.

    Raises:
        없음. ImportError/속성 누락은 None 반환.

    See Also:
        - calcBankExcessReturn : Excess Return 본 수식
        - isFinancialCompany : 분기 게이트
        - calcDFV : 통합 진입점

    AIContext:
        은행/금융지주 적정주가 답변 시 dFV/impliedPBR/excessReturn 인용.
        일반 DCF 대신 본 모델 사용 이유 (CapEx 부재) 설명.
    """
    result, _reason = _bankDFVWithReason(company, basePeriod=basePeriod, overrides=overrides)
    return result


def _bankDFVWithReason(
    company: Any, *, basePeriod: str | None = None, overrides: dict | None = None
) -> tuple[dict | None, str | None]:
    """calcBankDFV 본체. 값을 못 내면 (None, 이유)를 돌려준다.

    calcDFV 는 금융사가 이 모델에 실패해도 일반 기업 경로(DCF, 상대가치)로 넘기지 않는다.
    은행에는 설비투자와 운전자본이 없어 FCF 가 정의되지 않으므로, 일반 경로의 값은
    적정가가 아니다. 대신 이 이유를 그대로 결과에 싣는다.
    """
    try:
        from dartlab.analysis.financial._companyLookup import _getSharesOutstanding
        from dartlab.analysis.financial._valuationInputs import _valuationSeries
        from dartlab.analysis.valuation.bankValuation import calcBankExcessReturn
        from dartlab.core.utils.extract import getTTM
        from dartlab.core.utils.helpers import toDictBySnakeId
        from dartlab.synth.overrides import applyOverride
        from dartlab.synth.riskPremiums import loadDamodaranERP
    except ImportError:
        return None, "은행 모델 모듈을 불러오지 못했습니다."

    overrides = overrides or {}

    # Book Equity 추출 (BS, 최근 분기 말 값)
    book_equity: float | None = None
    try:
        bs = company.select("BS", ["자본총계"])
        parsed = toDictBySnakeId(bs)
        if parsed:
            data, periods = parsed
            if periods:
                latest = periods[0]
                eq_row = data.get("total_stockholders_equity") or {}
                v = eq_row.get(latest)
                if v and v > 0:
                    book_equity = float(v)
    except (AttributeError, KeyError, TypeError, ValueError):
        pass

    if not book_equity:
        return None, "자본총계를 공시에서 읽지 못했습니다."

    # ROE = 최근 4분기(TTM) 순이익 / 자본총계. 최근 1개 분기 순이익을 쓰면 ROE 가 연환산되지 않아
    # 4분의 1로 줄어든다. 결산 전 연도이면 가치평가 입력 시계열의 마지막 열이 TTM 이다.
    series, basis = _valuationSeries(company)
    net_income = None
    if series:
        # 최신 열에 값이 있는 키를 먼저 쓴다. 연간 시계열의 getTTM 은 마지막 열이 비면 그 앞 결산 연도
        # 값을 내므로, net_profit 이 결산 연도에만 있는 회사(기업은행)는 net_income 의 TTM 대신
        # 지난 결산 연도 값이 잡혔다.
        net_income = (
            getTTM(series, "IS", "net_profit", maxTrailingNones=0)
            or getTTM(series, "IS", "net_income", maxTrailingNones=0)
            or getTTM(series, "IS", "net_profit")
            or getTTM(series, "IS", "net_income")
        )
    if not net_income or net_income <= 0:
        return None, "최근 4분기 순이익이 없거나 적자라 초과수익 모델을 쓸 수 없습니다."

    roe_pct = net_income / book_equity * 100  # 한국 은행 일반 5~12%

    # Cost of Equity (CAPM, 은행 beta 0.95 기본)
    currency = getattr(company, "currency", "KRW")
    country = applyOverride(None, "countryCode", overrides)
    erp = loadDamodaranERP(countryCode=country, currency=currency)
    rf = erp["riskFreeRate"]
    market_erp = erp["totalERP"]
    bank_beta = 0.95  # Damodaran 한국 은행 평균
    ke = rf + bank_beta * market_erp

    # 영구성장률: Damodaran 권고 GDP 근접 2%
    g = applyOverride(2.0, "terminalGrowth", overrides)

    # Excess Return Model 호출
    bank = calcBankExcessReturn(
        bookEquity=book_equity,
        roe=roe_pct,
        costOfEquity=ke,
        growthRate=g,
        excessReturnYears=10,
    )

    if bank.get("method") == "skip" or not bank.get("equityValue"):
        return None, "초과수익 모델이 자기자본 가치를 계산하지 못했습니다."

    # 주식수는 정기보고서의 발행주식 총수에서 바로 읽는다. 예전에는 calcDcf 의 자기자본 가치를
    # 주당가치로 나눠 역산했는데, 은행은 DCF 값이 없어 늘 실패했다.
    # 주가로 주식수를 만들지 않는다. 가정 PBR 로 시총을 추정한 뒤 주가로 나누면 주당가치와
    # 주가의 비율에서 주가가 약분되어 상승여력이 주가와 무관한 상수가 된다.
    shares = _getSharesOutstanding(company)
    if not shares or shares <= 0:
        return None, "공시에서 발행주식 총수를 읽지 못했습니다."

    per_share = bank["equityValue"] / shares
    if per_share <= 0:
        return None, "주당 가치가 0 이하로 계산되었습니다."

    # 현재가 + upside
    currentPrice = _getCurrentPriceLight(company)
    upside = (per_share - currentPrice) / currentPrice * 100 if currentPrice and currentPrice > 0 else None

    opinion = _opinion(upside)
    # 상승여력을 못 구한 경우를 `abs(None or 0) < 30` 으로 처리하면 하필 'medium' 이
    # 된다. 검증할 수 없을 때 가장 높은 신뢰도가 붙는 셈이라 반대로 둔다.
    confidence = "low" if upside is None else ("medium" if abs(upside) < 30 else "low")

    fairValueRange = _bankCoeRange(calcBankExcessReturn, book_equity, roe_pct, ke, g, shares)
    holdReason = _bankHoldReason(currentPrice, shares, book_equity, roe_pct, ke, g)

    # 시나리오는 적정가 범위와 같은 자기자본비용 ±1%p 값이다. 범위와 다른 ±15% 밴드를 함께 실으면
    # 같은 블록에 범위가 둘 나온다. 범위를 못 구했을 때만 ±15% 근사치를 쓴다.
    if fairValueRange is not None:
        bull, bear = fairValueRange["high"], fairValueRange["low"]
        scenarioMethod: dict = {
            "method": "driverSensitivity",
            "drivers": {
                "bear": {"wacc": round(ke + 1.0, 2)},
                "base": {"wacc": round(ke, 2)},
                "bull": {"wacc": round(ke - 1.0, 2)},
            },
        }
    else:
        bull, bear = per_share * 1.15, per_share * 0.85
        scenarioMethod = {"method": "arithmeticPercentBand", "percent": 15.0}

    return withLabelNotice(
        {
            "dFV": round(per_share),
            "scenarios": {"bull": round(bull), "base": round(per_share), "bear": round(bear)},
            "scenarioMethod": scenarioMethod,
            "currentPrice": round(currentPrice) if currentPrice else None,
            "upside": round(upside, 1) if upside is not None else None,
            "opinion": opinion,
            "confidence": confidence,
            "primaryModel": "bankExcessReturn",
            "companyType": "금융",
            # 생애주기는 금융사에서 판정하지 않는다(매출 성장률이 정의되지 않음). 고정 단계를 붙이지 않는다.
            "lifeCyclePhase": None,
            "valuationBasis": dict(basis),
            "bankModel": {
                "bookEquity": book_equity,
                "netIncomeTTM": net_income,
                "sharesOutstanding": shares,
                "roe": round(roe_pct, 2),
                "costOfEquity": round(ke, 2),
                "impliedPBR": bank["impliedPBR"],
                "excessReturn": bank["excessReturn"],
                "pvExplicit": bank["pvExplicit"],
                "pvTerminal": bank["pvTerminal"],
                "warnings": bank["warnings"],
            },
            "qualityWACC": {"baseWACC": ke, "adjustedWACC": ke, "totalSpread": 0, "factors": []},
            "allMethods": {"bankExcessReturn": round(per_share)},
            "triangulation": {"checks": [], "confidence": confidence},
            "fairValueRange": fairValueRange,
            "holdReason": holdReason,
        },
        "opinion",
    ), None


def _bankCoeRange(calc: Any, bookEquity: float, roePct: float, ke: float, g: float, shares: float) -> dict | None:
    """자기자본비용을 ±1%p 움직였을 때의 주당 가치 범위.

    은행 가치는 자기자본비용 가정에 가장 크게 흔들린다. 다른 모델로 삼각검증할 수 없으므로
    그 가정의 폭을 적정가 범위로 쓴다.
    """
    values = []
    for coe in (ke + 1.0, ke - 1.0):
        if coe <= g:
            continue
        res = calc(bookEquity=bookEquity, roe=roePct, costOfEquity=coe, growthRate=g, excessReturnYears=10)
        eq = res.get("equityValue") if isinstance(res, dict) else None
        if eq and eq > 0:
            values.append(eq / shares)
    if len(values) < 2:
        return None
    return {"low": round(min(values)), "high": round(max(values)), "basis": "costOfEquity±1%p"}


def _bankHoldReason(
    currentPrice: float | None, shares: float, bookEquity: float, roePct: float, ke: float, g: float
) -> str | None:
    """현재 주가가 함의하는 자기자본비용과 모델 자기자본비용의 차이를 문장으로 쓴다.

    PBR = (ROE - g) / (CoE - g) 를 CoE 로 풀면 CoE = g + (ROE - g) / PBR 이다. 판단 보류(신뢰도 low)일
    때만 보고서에 쓰인다.
    """
    if not currentPrice or currentPrice <= 0 or bookEquity <= 0 or roePct <= g:
        return None
    pbr = currentPrice * shares / bookEquity
    if pbr <= 0:
        return None
    implied = g + (roePct - g) / pbr
    direction = "높아" if implied > ke else "낮아"
    view = "크게" if implied > ke else "작게"
    return (
        f"현재 주가가 함의하는 자기자본비용 {implied:.1f}%가 모델이 쓰는 {ke:.1f}%보다 {direction} "
        f"시장이 위험을 모델보다 {view} 보고 있습니다. 한 값으로 판정하지 않고 범위로 봅니다."
    )


def _opinion(upside: float | None) -> str:
    """상승여력을 투자의견 라벨로 바꾼다. 기준표는 `types.opinionFromUpside` 가 갖는다.

    예전에는 이 표를 세 파일이 글자까지 똑같이 복사해 갖고 있었다. 사용자에게 그대로
    보이는 판정이라 하나만 임계값을 옮기면 같은 회사가 화면마다 다른 의견을 받는다.
    """
    return opinionFromUpside(upside)
