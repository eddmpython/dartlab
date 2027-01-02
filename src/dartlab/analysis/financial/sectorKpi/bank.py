"""은행·금융지주 KPI. ROE, PBR, 대출채권 대비 순이자이익률, 대손비용률.

금융사는 매출원가와 설비투자가 없고 이자비용이 원가라서 영업이익률, 부채비율, ROIC 로
평가하면 값이 뜻을 잃는다(부채비율이 1000% 를 넘는 것이 정상이다). 이 모듈은 분기
손익계산서와 재무상태표에서 은행을 보는 지표를 계산한다.

CET1 비율은 재무제표 계정이 아니라 자본적정성 공시 표에 있어 여기서는 읽지 않는다.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from dartlab.core.memory import memoizedCalc
from dartlab.core.ratios import returnOnEquity

log = logging.getLogger(__name__)

# 순이자이익. 계정 매핑이 같은 값을 분기에 따라 `net_interest_expenses` 이름으로 담는다
# (KB금융 2025-Q4 까지, 신한지주와 기업은행은 전 기간). 이름은 비용이지만 값은 이자수익에서
# 이자비용을 뺀 양수다. 두 이름을 차례로 읽는다. 이자수익에서 이자비용을 빼서 만들지 않는
# 것은 기업은행처럼 이자수익 계정에 일부 항목만 매핑된 회사가 있어서다.
_NII_KEYS = ("net_interest_income", "net_interest_expenses")
_PROVISION_KEY = "expenses_of_allowance_for_doubtful_accounts"
_OWNER_NI_KEYS = ("net_incomenet_loss_for_the_year_attributable_toowners_of_parent_equity", "net_profit")
_OWNER_EQUITY_KEYS = ("equity_attributable_to_owners_of_parent", "owners_of_parent_equity", "total_stockholders_equity")

_QUARTER_RE = re.compile(r"(\d{4})-?Q([1-4])")
_YEAR_RE = re.compile(r"(\d{4})")
_HISTORY_QUARTERS = 8


def _periodKey(period: str | None) -> tuple[int, int] | None:
    """'2026-Q3', '2026Q3', '2025' 을 (연도, 분기) 로 바꾼다. 연도만 있으면 4분기로 본다."""
    if not period:
        return None
    text = str(period)
    match = _QUARTER_RE.search(text)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = _YEAR_RE.fullmatch(text.strip())
    if match:
        return int(match.group(1)), 4
    return None


def _row(series: dict, sj: str, keys: tuple[str, ...], n: int) -> list[float | None]:
    """여러 계정 이름을 분기마다 앞 이름부터 채워 한 줄로 만든다."""
    rows = series.get(sj, {}) if isinstance(series.get(sj), dict) else {}
    out: list[float | None] = [None] * n
    for key in keys:
        vals = rows.get(key) or []
        for i in range(min(n, len(vals))):
            if out[i] is None and isinstance(vals[i], (int, float)):
                out[i] = float(vals[i])
    return out


def _sumLast4(vals: list[float | None]) -> float | None:
    """최근 4개 분기 합. 하나라도 비면 None (빈 분기를 0 으로 채우면 연간 값이 줄어든다)."""
    if len(vals) < 4:
        return None
    last = vals[-4:]
    if any(v is None for v in last):
        return None
    return float(sum(last))  # type: ignore[arg-type]


def _avg(vals: list[float | None]) -> float | None:
    """None 을 뺀 평균."""
    clean = [v for v in vals if v is not None]
    return sum(clean) / len(clean) if clean else None


def _pct(num: float | None, den: float | None) -> float | None:
    """백분율. 분모가 0 이하이거나 값이 없으면 None."""
    if num is None or den is None or den <= 0:
        return None
    return round(num / den * 100, 2)


def _annualProvision(company: Any, cutoff: tuple[int, int] | None) -> tuple[float, float | None, str] | None:
    """결산 연도의 대손충당금전입액과 그해 말 대출채권. (전입액, 대출채권, 연도) 또는 None.

    분기 공시에 전입액이 빠진 회사(KB금융 2026년 분기)는 사업보고서의 연간 값만 있다.
    결산 전 연도 열("2026Q3")은 9개월 누적이라 쓰지 않는다.
    """
    from dartlab.analysis.financial._valuationInputs import _splitSeries

    try:
        series, periods = _splitSeries(company._buildFinanceSeries(freq="Y"))
    except (ValueError, KeyError, AttributeError):
        return None
    if not series or not periods:
        return None
    provisions = _row(series, "IS", (_PROVISION_KEY,), len(periods))
    loans = _row(series, "BS", ("loans",), len(periods))
    for i in range(len(periods) - 1, -1, -1):
        period = str(periods[i])
        if not _YEAR_RE.fullmatch(period.strip()):
            continue
        key = _periodKey(period)
        if cutoff is not None and key is not None and key > cutoff:
            continue
        amount = provisions[i]
        if amount is not None and amount > 0:
            return amount, loans[i], period
    return None


def _bankRoePbr(company, latest, ownerNi, equity, basePeriod) -> dict:
    # ROE, PBR
    niTtm = _sumLast4(ownerNi)
    ownersEquity = equity[-1]
    roePbr: dict = {"period": latest, "netIncomeTTM": niTtm, "ownersEquity": ownersEquity}
    roePbr["roe"] = returnOnEquity(niTtm, ownersEquity)
    if basePeriod is None and ownersEquity and ownersEquity > 0:
        try:
            from dartlab.analysis.financial._companyLookup import _getSharesOutstanding
            from dartlab.analysis.valuation._valuationInputAccess import _getCurrentPriceLight

            shares = _getSharesOutstanding(company)
            price = _getCurrentPriceLight(company)
        except (ImportError, AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
            log.debug("은행 PBR 입력 실패: %s", exc)
            shares, price = None, None
        if shares and shares > 0:
            bps = ownersEquity / shares
            roePbr["bps"] = round(bps)
            if price and price > 0:
                roePbr["currentPrice"] = round(price)
                roePbr["pbr"] = round(price / bps, 2)
    return roePbr


@memoizedCalc
def calcBankKpis(company: Any, *, basePeriod: str | None = None) -> dict | None:
    """은행·금융지주 핵심 KPI.

    Capabilities:
        - ROE: 최근 4개 분기 지배주주 순이익 / 분기 말 지배주주 자본.
        - PBR: 현재가 / (지배주주 자본 / 발행주식 총수). basePeriod 가 있으면 계산하지 않는다.
        - 대출채권 대비 순이자이익률: 최근 4개 분기 순이자이익 / 5개 분기 말 대출채권 평균.
        - 대손비용률: 최근 4개 분기 대손충당금전입액 / 대출채권 평균. 분기 값이 없으면 직전 결산 연도.

    Guide:
        공시 NIM 은 이자수익자산 전체가 분모라 이 비율보다 낮다. 분모를 대출채권으로 둔
        이유는 재무제표에서 이자수익자산 합계를 읽을 수 없어서다.

    When:
        isFinancialCompany 가 True 인 회사의 수익성·건전성 블록.

    How:
        분기 시계열(freq="Q")에서 계정을 읽어 4개 분기 합과 평균으로 계산한다.

    Requires:
        company._buildFinanceSeries(freq="Q") 에 순이자이익과 대출채권 계정.

    Raises:
        없음. 시계열을 못 만들면 None.

    Returns:
        dict | None
            roePbr : dict (roe, pbr, bps, currentPrice, ownersEquity, netIncomeTTM, period)
            netInterest : dict (latest %, niiTTM, avgLoans, history)
            creditCost : dict | None (latest %, provision, basis "ttm" 또는 "annual", period)
            period : str (기준 분기)

    Example:
        >>> calcBankKpis(Company("105560"))["roePbr"]["roe"]
        10.47

    See Also:
        - dispatcher.sectorKpi : 섹터 자동 라우팅.
        - analysis.valuation.bankDFV : 같은 TTM 순이익으로 초과수익 모델 적정가 계산.

    AIContext:
        금융사 수익성(ROE)과 시장 평가(PBR), 이자마진, 건전성(대손비용률) 인용.
    """
    from dartlab.analysis.financial._valuationInputs import _splitSeries

    try:
        series, periods = _splitSeries(company._buildFinanceSeries(freq="Q"))
    except (ValueError, KeyError, AttributeError) as exc:
        log.debug("은행 KPI 분기 시계열 실패: %s", exc)
        return None
    if not series or not periods:
        return None

    labels = [str(p) for p in periods]
    cutoff = _periodKey(basePeriod) if basePeriod else None
    end = len(labels)
    if cutoff is not None:
        end = 0
        for i, label in enumerate(labels):
            key = _periodKey(label)
            if key is not None and key <= cutoff:
                end = i + 1
        if end == 0:
            return None

    n = len(labels)
    nii = _row(series, "IS", _NII_KEYS, n)[:end]
    provision = _row(series, "IS", (_PROVISION_KEY,), n)[:end]
    ownerNi = _row(series, "IS", _OWNER_NI_KEYS, n)[:end]
    loans = _row(series, "BS", ("loans",), n)[:end]
    equity = _row(series, "BS", _OWNER_EQUITY_KEYS, n)[:end]
    labels = labels[:end]
    latest = labels[-1]

    result: dict = {"period": latest}

    roePbr = _bankRoePbr(company, latest, ownerNi, equity, basePeriod)
    if roePbr.get("roe") is not None or roePbr.get("pbr") is not None:
        result["roePbr"] = roePbr

    # 대출채권 대비 순이자이익률
    niiTtm = _sumLast4(nii)
    avgLoans = _avg(loans[-5:])
    history: list[dict] = []
    for i in range(max(0, len(labels) - _HISTORY_QUARTERS), len(labels)):
        prevLoan = loans[i - 1] if i > 0 else None
        quarterAvg = _avg([loans[i], prevLoan])
        quarterNii = nii[i]
        ratio = _pct(quarterNii * 4, quarterAvg) if quarterNii is not None else None
        history.append({"period": labels[i], "nii": quarterNii, "loans": loans[i], "ratio": ratio})
    if niiTtm is not None or any(h["nii"] is not None for h in history):
        result["netInterest"] = {
            "latest": _pct(niiTtm, avgLoans),
            "niiTTM": niiTtm,
            "avgLoans": avgLoans,
            "history": history,
        }

    # 대손비용률
    provTtm = _sumLast4(provision)
    if provTtm is not None and provTtm > 0:
        result["creditCost"] = {
            "latest": _pct(provTtm, avgLoans),
            "provision": provTtm,
            "basis": "ttm",
            "period": latest,
        }
    else:
        annual = _annualProvision(company, cutoff)
        if annual is not None:
            amount, yearLoans, year = annual
            result["creditCost"] = {
                "latest": _pct(amount, yearLoans),
                "provision": amount,
                "basis": "annual",
                "period": year,
            }

    if len(result) <= 1:
        return None
    return result
