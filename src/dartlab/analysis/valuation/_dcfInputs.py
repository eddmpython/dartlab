"""DCF helpers — 12 데이터 추출/정규화/프로젝션 헬퍼.

_getFcfFromSeries / _getNetDebt / _fcfHistory — series → FCF/순차입금 추출.
_normalizeBaseFcf / _fallbackOcfBasedFcf / _fallbackNormalizedEarningsFcf / _resolveBaseFcf — base FCF 정규화.
_projectFcf / _computeExitMultipleTv — DCF 프로젝션.
_normalizedEarnings — 정상화 이익.
_estimateSectorPsr / _epsGrowth3Y — 가치 헬퍼.

dcf.py 의 god module 분리 일환. public 7 valuation 함수가 import 로 호출.
"""

from __future__ import annotations

from math import isfinite
from typing import Optional

from dartlab.analysis.valuation._parentBasis import parentEquityValues, parentProfitLatest, parentProfitValues
from dartlab.core.ratios import returnOnEquity
from dartlab.core.utils.calc import cagr as _cagr
from dartlab.core.utils.extract import getAnnualValues, getLatest, getRevenueGrowth3Y, getTTM
from dartlab.frame.sector import SectorParams

FINANCIAL_BUSINESS_REASON = (
    "연결 재무제표에 금융업의 채권과 차입금이 포함되어 순차입금과 잉여현금흐름으로 주당 가치를 계산할 수 없습니다."
)


def _getFcfFromSeries(series: dict, annual: bool = False) -> Optional[float]:
    """FCF = 영업CF - CAPEX."""
    if not series or getattr(series, "flowBlockedReason", None):
        return None
    keys = ("operating_cashflow", "purchase_of_property_plant_and_equipment")
    flows = [getAnnualValues(series, "CF", key) for key in keys]
    if not flows[0] or len(flows[0]) != len(flows[1]):
        return None
    if annual:
        ocf, capex = (values[-1] for values in flows)
    else:
        ocf, capex = (getTTM(series, "CF", key, maxTrailingNones=0) for key in keys)
    if ocf is None or capex is None or not isfinite(ocf) or not isfinite(capex):
        return None
    return ocf - abs(capex)


def _filingDebt(series: dict) -> tuple[float | None, float | None, str]:
    """기말 공시에서 WACC용 총차입금과 주주가치 전환에 한 번 공제할 현금을 함께 확인한다."""
    entries = getattr(series, "debtInputs", None)
    periods = getattr(series, "flowPeriods", None)
    if not entries or not periods:
        return None, None, "balanceSheet"
    period = periods[-1]
    cash = "ifrs-full_CashAndCashEquivalents"
    current = "ifrs-full_CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings"
    short = "dart_CurrentLoansReceived"
    portion = "ifrs-full_CurrentPortionOfLongtermBorrowings"
    long = {"ifrs-full_LongtermBorrowings", "ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived"}
    other = {
        "ifrs-full_NoncurrentPortionOfNoncurrentBondsIssued",
        "ifrs-full_CurrentLeaseLiabilities",
        "ifrs-full_NoncurrentLeaseLiabilities",
    }
    known = entries.keys() & ({cash, current, short, portion} | long | other)
    if (current in known and known & {short, portion}) or len(known & long) > 1:
        return None, None, "overlappingDebt"
    if not (known & {current, short} and known & long):
        # 다른 양식의 일부 계정만으로 전체 부채를 다시 구성하지 않는다.
        return None, None, "balanceSheet"
    if cash not in known:
        return None, None, "missingCash"
    receipts = set()
    for key in known:
        item = entries[key]
        amount = item.get("amount")
        if item.get("reason") or amount is None or not isfinite(amount):
            return None, None, "uncertainAmount"
        if item.get("period") != period or item.get("currency") != "KRW" or item.get("fsDiv") != "CFS":
            return None, None, "inconsistentStatement"
        receipts.add(item.get("rceptNo"))
    if len(receipts) != 1 or None in receipts:
        return None, None, "inconsistentFiling"
    debt = sum(entries[key]["amount"] for key in sorted(known - {cash}))
    return debt, entries[cash]["amount"], "filing"


_FINANCIAL_BUSINESS_BALANCES = (
    "financial_institution_receivables",
    "installment_loan_receivables",
    "loans",
    "insurance_contract_liabilities",
    "deposits_from_customers",
)
_REPORTABLE_SEGMENT_SHARE = 0.10


def _consolidatesFinancialBusiness(series: dict) -> bool:
    """금융업 채권·부채가 총자산의 10%(기업회계기준서 제1108호의 보고부문 기준) 이상인지 확인한다."""
    latest = {
        key: (getAnnualValues(series, "BS", key) or [None])[-1]
        for key in ("total_assets", *_FINANCIAL_BUSINESS_BALANCES)
    }
    assets = latest.pop("total_assets")
    if not assets or assets <= 0:
        return False
    return max((abs(value) for value in latest.values() if value is not None), default=0) / assets >= (
        _REPORTABLE_SEGMENT_SHARE
    )


def _fcfIssue(series: dict) -> str | None:
    """최근 12개월 잉여현금흐름으로 기업가치를 계산할 수 없는 이유. 계산할 수 있으면 None."""
    if _consolidatesFinancialBusiness(series):
        return FINANCIAL_BUSINESS_REASON
    fcf = _getFcfFromSeries(series)
    if fcf is None:
        return getattr(series, "flowBlockedReason", None) or (
            "최근 12개월 영업활동현금흐름과 설비투자를 공시에서 확인할 수 없습니다."
        )
    if fcf <= 0:
        return "최근 12개월 잉여현금흐름이 0 이하라 현금흐름 할인으로 가치를 계산할 수 없습니다."
    return None


def _discountFcff(
    flows: list[float], waccPct: float | list[float], terminalGrowthPct: float
) -> tuple[float | None, float | None, str | None]:
    """연도별 기업 잉여현금흐름을 그해 할인율로 할인한다. 반환: (기업가치, 영구가치, 계산하지 못한 이유)."""
    rates = waccPct if isinstance(waccPct, list) else [waccPct] * len(flows)
    if not flows or len(rates) != len(flows) or not all(isfinite(flow) for flow in flows):
        return None, None, "전망 기간의 기업 잉여현금흐름을 확인할 수 없습니다."
    if rates[-1] <= terminalGrowthPct or any(rate <= -100 for rate in rates):
        return None, None, "할인율이 영구성장률 이하라 영구가치를 계산할 수 없습니다."
    if flows[-1] <= 0:
        return None, None, "전망 마지막 해의 기업 잉여현금흐름이 0 이하라 영구가치를 계산할 수 없습니다."
    terminalValue = flows[-1] * (1 + terminalGrowthPct / 100) / ((rates[-1] - terminalGrowthPct) / 100)
    present, discount = 0.0, 1.0
    for flow, rate in zip(flows, rates):
        discount *= 1 + rate / 100
        present += flow / discount
    return present + terminalValue / discount, terminalValue, None


class _QuarterSeries(dict):
    """분기 시계열과 마지막 분기의 차입금 원문."""

    debtInputs: dict
    flowPeriods: list[str]


def _withDebtEvidence(series: dict, debtEvidence: dict | None, period: str) -> _QuarterSeries:
    """공급 계층이 보존한 차입금 원문을 시계열에 붙여 dcf 와 같은 순차입금을 계산하게 한다."""
    out = _QuarterSeries(series)
    out.debtInputs = (debtEvidence or {}).get(period, {})
    out.flowPeriods = [period]
    return out


def _resolveNetDebt(series: dict) -> tuple[float | None, str]:
    """유동·비유동 구분이 확인되는 원문을 우선하고, 나머지는 기존 기말 계정을 쓴다."""
    if _consolidatesFinancialBusiness(series):
        return None, "financialBusiness"
    gross, cash, source = _filingDebt(series)
    if source != "balanceSheet":
        return (gross - cash if gross is not None and cash is not None else None), source
    keys = ("shortterm_borrowings", "longterm_borrowings", "debentures", "cash_and_cash_equivalents")
    rows = [getAnnualValues(series, "BS", key) for key in keys]
    if len({len(row) for row in rows if row}) != 1:
        return None, "missingBalance"
    stb, ltb, bonds, cash = (row[-1] if row and row[-1] is not None and isfinite(row[-1]) else None for row in rows)
    if cash is None or all(value is None for value in (stb, ltb, bonds)):
        return None, "missingBalance"
    return (stb or 0) + (ltb or 0) + (bonds or 0) - cash, "balanceSheet"


def _getNetDebt(series: dict) -> float | None:
    """순차입금 = 총차입금 - 현금."""
    return _resolveNetDebt(series)[0]


def _fcfHistory(series: dict) -> list[Optional[float]]:
    """연간 FCF 시계열 (영업CF - CAPEX)."""
    ocfVals = getAnnualValues(series, "CF", "operating_cashflow")
    capexVals = getAnnualValues(series, "CF", "purchase_of_property_plant_and_equipment")
    if not ocfVals:
        return []
    result: list[Optional[float]] = []
    for i in range(len(ocfVals)):
        o = ocfVals[i]
        c = capexVals[i] if i < len(capexVals) else None
        if o is None:
            result.append(None)
        elif c is None:
            result.append(None)
        else:
            result.append(o - abs(c))
    return result


def _normalizeBaseFcf(series: dict, fcfCurrent: float | None, fcfHist: list, warnings: list[str]) -> float | None:
    """사이클 기업 mid-cycle FCF 정규화. 최근 FCF 가 극단 왜곡이면 중앙값 채택."""
    positiveFcfs = [f for f in fcfHist if f is not None and f > 0]
    if len(positiveFcfs) < 3:
        return fcfCurrent
    midCycleFcf = sorted(positiveFcfs)[len(positiveFcfs) // 2]
    if fcfCurrent is not None and fcfCurrent > 0:
        ratio = fcfCurrent / midCycleFcf if midCycleFcf > 0 else 1
        if ratio > 1.8 or ratio < 0.5:
            warnings.append(f"사이클 정규화: mid-cycle FCF 적용 (최근 대비 {ratio:.1f}배 괴리)")
            return midCycleFcf
        return fcfCurrent
    warnings.append("FCF 음수 → mid-cycle 양수 FCF 중앙값으로 대체")
    return midCycleFcf


def _fallbackOcfBasedFcf(series: dict, warnings: list[str]) -> float | None:
    """FCF 부재 시 영업CF × 할인률 fallback (호황기 과대 방지)."""
    ocfHist = getAnnualValues(series, "CF", "operating_cashflow")
    positiveOcfs = [v for v in ocfHist if v is not None and v > 0]
    allOcfs = [v for v in ocfHist if v is not None]
    if len(positiveOcfs) >= 3:
        midOcf = sorted(positiveOcfs)[len(positiveOcfs) // 2]
        lossRatio = 1 - len(positiveOcfs) / max(len(allOcfs), 1) if allOcfs else 0
        discount = 0.5 if lossRatio >= 0.5 else 0.7
        warnings.append(f"FCF 음수 → mid-cycle 영업CF × {discount * 100:.0f}%로 대체 (적자비율 {lossRatio * 100:.0f}%)")
        return midOcf * discount
    ocf = getTTM(series, "CF", "operating_cashflow")
    if ocf is not None and ocf > 0:
        warnings.append("FCF 음수/미확인 → 영업CF × 70%로 대체 추정")
        return ocf * 0.7
    return None


def _fallbackNormalizedEarningsFcf(series: dict, warnings: list[str]) -> float | None:
    """Damodaran normalized earnings — 정상 OPM × 현재 매출 → FCF proxy."""
    oiHist = getAnnualValues(series, "IS", "operating_profit")
    revHist = getAnnualValues(series, "IS", "sales")
    if not (oiHist and revHist):
        return None
    margins = [
        oi / rev for oi, rev in zip(oiHist, revHist) if oi is not None and rev is not None and rev > 0 and oi > 0
    ]
    if not margins:
        return None
    normalMargin = sorted(margins)[len(margins) // 2]
    latestRev = next((v for v in reversed(revHist) if v is not None and v > 0), None)
    if not (latestRev and normalMargin > 0):
        return None
    warnings.append(f"Normalized earnings: 정상 OPM {normalMargin * 100:.1f}% × 현재 매출 → FCF proxy")
    return latestRev * normalMargin * 0.65


def _resolveBaseFcf(series: dict, warnings: list[str]) -> tuple[float | None, list]:
    """기준 FCF 결정: series → mid-cycle → OCF fallback → normalized earnings."""
    fcfCurrent = _getFcfFromSeries(series)
    fcfHist = _fcfHistory(series)
    if fcfCurrent is None:
        warnings.append(
            getattr(series, "flowBlockedReason", None) or "같은 기간의 CAPEX·영업현금흐름 근거가 부족합니다."
        )
        return None, fcfHist
    fcfCurrent = _normalizeBaseFcf(series, fcfCurrent, fcfHist, warnings)
    if fcfCurrent is None or fcfCurrent <= 0:
        fcfCurrent = _fallbackOcfBasedFcf(series, warnings)
    if fcfCurrent is None or fcfCurrent <= 0:
        fcfCurrent = _fallbackNormalizedEarningsFcf(series, warnings)
    return fcfCurrent, fcfHist


def _projectFcf(
    fcfCurrent: float,
    initialGrowth: float,
    tg: float,
    projectionYears: int,
    proformaFCF: list[float | None] | None,
    warnings: list[str],
) -> list[float]:
    """Pro Forma 우선 → 아니면 (initialGrowth → tg) blend 로 FCF 시계열 예측."""
    if proformaFCF is not None:
        pf: list[float] = []
        for year, amount in enumerate(proformaFCF[:projectionYears], 1):
            if amount is None or not isfinite(amount):
                warnings.append(f"전망 {year}년 차의 기업 잉여현금흐름(FCFF)을 확인할 수 없습니다.")
                return []
            pf.append(float(amount))
        if not pf:
            warnings.append("추정재무제표에 FCFF 전망이 없습니다.")
            return []
        if len(pf) < projectionYears:
            warnings.append(f"전망 {len(pf)}년 이후 FCFF에 영구성장률을 적용합니다.")
            while len(pf) < projectionYears:
                pf.append(pf[-1] * (1 + tg / 100))
        return pf

    projections: list[float] = []
    prevFcf = fcfCurrent
    for yr in range(1, projectionYears + 1):
        blend = (yr - 1) / max(projectionYears - 1, 1)
        growth = initialGrowth * (1 - blend) + tg * blend
        proj = prevFcf * (1 + growth / 100)
        projections.append(proj)
        prevFcf = proj
    return projections


def _computeExitMultipleTv(
    series: dict,
    sectorParams: SectorParams | None,
    initialGrowth: float,
    tg: float,
    projectionYears: int,
    wacc: float,
    pvFcfs: float,
    netDebt: float,
    shares: int | None,
) -> tuple[float | None, float | None, float | None, float | None]:
    """Exit Multiple TV 교차검증 — EBITDA × 섹터 exit multiple. (tv, ev, perShare, mult)."""
    exitMult = sectorParams.exitMultiple if sectorParams and sectorParams.exitMultiple else None
    if not (exitMult and exitMult > 0):
        return None, None, None, None
    oi = getTTM(series, "IS", "operating_profit") or getTTM(series, "IS", "operating_income")
    if oi is None or oi <= 0:
        return None, None, None, exitMult
    dep = getTTM(series, "CF", "depreciation_and_amortization")
    if dep is None:
        ta = getLatest(series, "BS", "tangible_assets") or 0
        ia = getLatest(series, "BS", "intangible_assets") or 0
        dep = ta * 0.05 + ia * 0.1
    ebitda = oi + (dep or 0)
    if ebitda <= 0:
        return None, None, None, exitMult
    projEbitda = ebitda
    for yr in range(1, projectionYears + 1):
        blend = (yr - 1) / max(projectionYears - 1, 1)
        g = initialGrowth * (1 - blend) + tg * blend
        projEbitda *= 1 + g / 100
    exitTv = projEbitda * exitMult
    pvExitTv = exitTv / (1 + wacc / 100) ** projectionYears
    exitEv = pvFcfs + pvExitTv
    exitEqValue = exitEv - netDebt
    exitPerShare = exitEqValue / shares if shares and shares > 0 else None
    return exitTv, exitEv, exitPerShare, exitMult


def _normalizedEarnings(series: dict, shares: int | None) -> tuple[float | None, float | None, bool]:
    """경기순환 조정 정규화 수익 -- Damodaran/CFA 표준.

    방법: 과거 3-5년 평균 ROE x 현재 BPS (mid-cycle earnings)
    Returns: (normalizedNI, normalizedEps, wasNormalized)
    """
    # 주당 수익이라 순이익과 자본 모두 지배주주 기준이다(비지배지분이 없으면 연결과 같다).
    niVals = parentProfitValues(series)
    eqVals = parentEquityValues(series)

    if not niVals or not eqVals or len(niVals) < 3 or len(eqVals) < 3:
        return None, None, False

    # 최근 3-5년 ROE 평균
    n = min(len(niVals), len(eqVals), 5)
    roes: list[float] = []
    for i in range(-n, 0):
        ni = niVals[i] if abs(i) <= len(niVals) else None
        eq = eqVals[i] if abs(i) <= len(eqVals) else None
        roe = returnOnEquity(ni, eq)
        if roe is not None:
            roes.append(roe / 100)

    if len(roes) < 2:
        return None, None, False

    avgRoe = sum(roes) / len(roes)
    currentEquity = eqVals[-1]
    if currentEquity is None or currentEquity <= 0:
        return None, None, False

    normalizedNi = currentEquity * avgRoe
    normalizedEps = normalizedNi / shares if shares and shares > 0 else None

    # TTM 대비 30% 이상 차이나면 정규화 적용
    ttmNi = parentProfitLatest(series)
    if ttmNi and ttmNi > 0 and normalizedNi > 0:
        divergence = abs(ttmNi - normalizedNi) / max(ttmNi, normalizedNi)
        return normalizedNi, normalizedEps, divergence > 0.3

    return normalizedNi, normalizedEps, True


def _estimateSectorPsr(sp: SectorParams) -> float:
    """섹터 PSR 추정 -- PER × 순이익률 가정으로 역산."""
    # 일반적으로 PSR = PER × 순이익률
    # 순이익률 모르면 섹터 평균 5% 가정
    estimatedMargin = 0.05
    psr = sp.perMultiple * estimatedMargin
    return round(max(psr, 0.3), 2)


def _epsGrowth3Y(series: dict, shares: int) -> Optional[float]:
    """EPS 3년 CAGR (%). EPS 는 지배주주 순이익 기준이다."""
    niVals = parentProfitValues(series)
    if not niVals or len(niVals) < 4 or shares <= 0:
        return None

    recent = niVals[-4:]
    validNi = [v for v in recent if v is not None and v > 0]
    if len(validNi) < 2:
        return None

    epsStart = validNi[0] / shares
    epsEnd = validNi[-1] / shares
    if epsStart <= 0 or epsEnd <= 0:
        return None

    years = len(validNi) - 1
    cagr = _cagr(epsStart, epsEnd, years)
    # PEG 산출용 상한: 50% (사이클 기업 적자→흑전 시 수천% 방지)
    return min(cagr, 50.0) if cagr is not None else None


# ── 민감도 분석 ──────────────────────────────────────────────


__all__ = [
    "FINANCIAL_BUSINESS_REASON",
    "_computeExitMultipleTv",
    "_discountFcff",
    "_epsGrowth3Y",
    "_estimateSectorPsr",
    "_fallbackNormalizedEarningsFcf",
    "_fallbackOcfBasedFcf",
    "_fcfHistory",
    "_fcfIssue",
    "_getFcfFromSeries",
    "_getNetDebt",
    "_normalizedEarnings",
    "_normalizeBaseFcf",
    "_projectFcf",
    "_resolveBaseFcf",
    "_withDebtEvidence",
]
