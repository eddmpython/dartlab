"""valuation.py 공통 헬퍼: sectorKey 매핑 / price fetch / series + shares 추출."""

from __future__ import annotations

import logging
import re
from copy import copy, deepcopy
from math import isclose
from typing import Any

from dartlab.analysis.financial._companyLookup import _getSectorParams, _getSharesOutstandingInput
from dartlab.core.utils.extract import AnnualSeries
from dartlab.gather.types import isOptionalSourceError

log = logging.getLogger(__name__)


def _historicalValuationBlock(basePeriod: str | None, method: str) -> dict | None:
    """시장·공시 vintage가 없는 과거 가치평가 결론을 공통 차단한다."""
    if basePeriod is None:
        return None
    reason = (
        "과거 재무기간에 대응하는 공시 가용일·주가·시가총액·주식수 vintage가 "
        "완전히 고정되지 않아 가치와 투자 신호를 발행할 수 없습니다."
    )
    return {
        "status": "blocked",
        "assessmentStatus": "blocked",
        "method": method,
        "basePeriod": basePeriod,
        "blockedReason": reason,
        "pointInTime": False,
        "value": None,
    }


_IG_TO_SECTOR_KEY: dict[str, str] = {
    "SEMICONDUCTOR": "반도체",
    "AUTO": "자동차",
    "CHEMICAL": "화학",
    "METALS": "철강",
    "CONSTRUCTION": "건설",
    "CONSTRUCTION_MATERIALS": "건설",
    "BANK": "금융/은행",
    "INSURANCE": "금융/보험",
    "DIVERSIFIED_FINANCIALS": "금융/증권",
    "SOFTWARE": "IT/소프트웨어",
    "IT_SERVICE": "IT/소프트웨어",
    "INTERNET": "IT/소프트웨어",
    "TECH_HARDWARE": "전자/하드웨어",
    "DISPLAY": "디스플레이",
    "TELECOM": "통신",
    "RETAIL": "유통",
    "FOOD_BEV_TOBACCO": "식품",
    "FOOD_STAPLES": "식품",
    "HOUSEHOLD": "식품",
    "PHARMA_BIO": "제약/바이오",
    "HEALTHCARE_EQUIP": "제약/바이오",
    "UTILITIES": "전력/에너지",
    "ELECTRIC": "전력/에너지",
    "GAS_UTILITY": "전력/에너지",
    "ENERGY_EQUIP": "에너지/자원",
    "OIL_GAS": "에너지/자원",
    "CAPITAL_GOODS": "산업재",
    "MACHINERY": "산업재",
    "TRANSPORTATION": "산업재",
    "COMMERCIAL_SERVICE": "산업재",
    "SHIPBUILDING": "조선",
    "CONSUMER_DURABLES": "섬유/의류",
    "CONSUMER_SERVICE": "유통",
    "MEDIA_ENTERTAINMENT": "미디어/엔터",
    "MEDIA": "미디어/엔터",
    "GAME": "게임",
    "REAL_ESTATE": "부동산",
    "REIT": "부동산",
    "AEROSPACE_DEFENSE": "산업재",
    "HOTEL_LEISURE": "유통",
}


def _resolveSectorKey(company: Any) -> str | None:
    """company.sector에서 SECTOR_ELASTICITY 키를 추출."""
    try:
        sectorInfo = company.sector
        if sectorInfo is None:
            return None
        igName = sectorInfo.industryGroup.name
        return _IG_TO_SECTOR_KEY.get(igName)
    except (AttributeError, ValueError):
        return None


# price fetch 함수 레벨 상한. 하위 httpx timeout(10s)·소스 재시도와 무관하게
# 이 함수가 스스로 걸 수 있는 최대 시간이다. 2026-08-04 CI test-full 에서
# 상한 없는 이 호출이 러너 네트워크 지연으로 43분을 서서 job 이 타임아웃됐다
# (이슈 #105). 가격 컨텍스트는 보조 입력이라 초과 시 None 강등이 맞다.
_PRICE_FETCH_TIMEOUT_SEC = 20.0


def _fetchPriceContext(company: Any) -> dict | None:
    """gather.price에서 현재가/시총 가져오기 (sync, 상한 20s).

    같은 company에 대해 세션 내 1회만 네트워크 호출.
    실패·타임아웃 시 None 반환 -- 시가 의존 calc만 graceful skip.
    """
    cache = getattr(company, "_cache", None)
    _KEY = "_priceContext"
    if cache is not None and _KEY in cache:
        return cache[_KEY]

    stockCode = getattr(company, "stockCode", None)
    if not stockCode:
        return None

    result = None
    try:
        from dartlab.gather.types import GatherError
    except ImportError:  # gather 미탑재 환경: 가격 컨텍스트 자체가 불가
        if cache is not None:
            cache[_KEY] = None
        return None
    try:
        import asyncio

        from dartlab.gather.infra.http import runAsync
        from dartlab.gather.sources.price import _freshMarketQuote, fetch

        snapshot = _freshMarketQuote(stockCode, "KR")
        if snapshot is None:
            snapshot = runAsync(asyncio.wait_for(fetch(stockCode, market="KR"), timeout=_PRICE_FETCH_TIMEOUT_SEC))
        if snapshot is not None:
            result = {
                "currentPrice": snapshot.current,
                "marketCap": snapshot.marketCap,
                "per": snapshot.per,
                "pbr": snapshot.pbr,
                "isStale": getattr(snapshot, "is_stale", False),
                "priceSource": getattr(snapshot, "source", None),
                "fetchedAt": getattr(snapshot, "fetched_at", None),
            }
    except (ImportError, OSError, RuntimeError, AttributeError, GatherError):
        # TimeoutError 는 OSError 계열이라 상한 초과도 여기로 강등된다.
        log.debug("price fetch 실패: %s", stockCode)
    except Exception as exc:
        if not isOptionalSourceError(exc):
            raise
        log.debug("price fetch 실패: %s", stockCode)

    if cache is not None:
        cache[_KEY] = result
    return result


_PARTIAL_YEAR = re.compile(r"(\d{4})Q([1-3])")
_FLOW_STATEMENTS = ("IS", "CF")
_VALUATION_SERIES_KEY = "_valuationSeries_v2"
_DCF_FLOWS = ("operating_cashflow", "purchase_of_property_plant_and_equipment")


def _flowPeriods(year: int, quarter: int) -> list[str]:
    """기준 분기까지 연속하는 네 분기의 회계 기간."""
    end = year * 4 + quarter
    return [f"{i // 4}-Q{i % 4 + 1}" for i in range(end - 4, end)]


def _bindFlowEvidence(out: AnnualSeries, source: dict | None, periods: list[str]) -> None:
    """같은 시계열의 원문과 분기 합을 고정한다. 다른 범위·통화를 섞으면 DCF를 보류한다."""
    out.flowPeriods = periods
    out.debtInputs = deepcopy(getattr(source, "debtEvidence", {}).get(periods[-1], {}))
    evidence = getattr(source, "flowEvidence", None)
    if not evidence:
        return
    out.flowEvidence = deepcopy({p: evidence.get(p, {}) for p in periods})
    scopes = set()
    for key in _DCF_FLOWS:
        amounts = []
        for period in periods:
            entry = out.flowEvidence[period].get(key) or {}
            if entry.get("value") is None:
                out.flowBlockedReason = f"{period} {key}의 분기 금액 근거가 부족합니다."
                return
            scopes.add((entry.get("fsDiv"), entry.get("currency")))
            amounts.append(entry["value"])
        value = (out.get("CF", {}).get(key) or [None])[-1]
        if value is None or not isclose(sum(amounts), value, rel_tol=1e-12, abs_tol=1e-6):
            out.flowBlockedReason = f"{key}의 분기 합계와 평가 기간 금액이 일치하지 않습니다."
            return
    if len(scopes) != 1 or not all(next(iter(scopes))):
        out.flowBlockedReason = "영업현금흐름과 설비투자의 연결 범위 또는 통화가 일치하지 않습니다."


def _lastFourQuarterSum(vals: list | None) -> float | None:
    """분기 값 마지막 4개의 합. 최신 분기가 비었거나 4개 중 하나라도 없으면 None."""
    if not vals or len(vals) < 4 or vals[-1] is None:
        return None
    lastFour = vals[-4:]
    if any(v is None for v in lastFour):
        return None
    return float(sum(lastFour))


def _splitSeries(built: Any) -> tuple[dict | None, list | None]:
    """_buildFinanceSeries 결과를 (series, periods) 로 나눈다."""
    if built is None:
        return None, None
    if isinstance(built, tuple):
        return built[0], (built[1] if len(built) > 1 else None)
    return built, None


def _replacePartialFlows(out: AnnualSeries, quarterly: dict | None, width: int) -> None:
    """최근 네 분기에 맞는 손익·현금흐름만 합산하고 누적액이 남지 않게 한다."""
    for sj in _FLOW_STATEMENTS:
        rows = out.get(sj)
        if not isinstance(rows, dict):
            continue
        qRows = (quarterly or {}).get(sj, {})
        for key, vals in rows.items():
            if not vals:
                continue
            replaced = list(vals)
            qValues = qRows.get(key)
            aligned = qValues is not None and len(qValues) == width
            replaced[-1] = _lastFourQuarterSum(qValues) if aligned else None
            rows[key] = replaced


def _partialYearBasis(out: AnnualSeries, periods: list, last: str) -> dict:
    """손익 근거를 확인해 최근 네 분기 또는 직전 결산 연도를 표시한다."""
    income = out.get("IS", {}) if isinstance(out.get("IS"), dict) else {}
    # 은행은 매출 계정이 없고 순이익이 net_income 에만 있는 회사가 있다(기업은행).
    hasTtm = any(
        (income.get(key) or [None])[-1] is not None for key in ("sales", "revenue", "net_profit", "net_income")
    )
    if hasTtm:
        return {"basePeriod": last, "basis": "ttm", "label": f"{last} TTM"}
    if not getattr(out, "flowBlockedReason", None):
        out.flowBlockedReason = f"{last}까지의 최근 4개 분기 손익을 현금흐름과 같은 기간으로 확인할 수 없습니다."
    previous = str(periods[-2]) if len(periods) > 1 else None
    return {
        "basePeriod": previous,
        "basis": "annual",
        "reason": f"{last}까지 최근 4개 분기 공시가 모자라 {previous or '직전'} 결산 연도 값을 씁니다.",
    }


def _buildValuationSeries(company: Any) -> tuple[AnnualSeries | None, dict]:
    """연간 시계열의 마지막 부분 연도 열을 최근 4분기 합(TTM)으로 교체한다.

    연간 시계열의 마지막 열이 "2026Q3" 처럼 결산 전 연도이면 손익과 현금흐름 값은
    그해 1~3분기 누적이다. 그대로 쓰면 최근 실적이 9개월치로 줄어든다. 그 열의 손익과
    현금흐름은 분기 시계열의 최근 4분기 합으로 교체하고, 구할 수 없으면 비워 두어
    직전 결산 연도 값이 최신 값이 되게 한다. 재무상태표는 그 분기 말 값이라 그대로 둔다.
    """
    try:
        series, periods = _splitSeries(company._buildFinanceSeries(freq="Y"))
    except (ValueError, KeyError, AttributeError):
        return None, {}
    if not series:
        return None, {}

    from dartlab.analysis.valuation._parentBasis import fillParentProfit

    out = AnnualSeries({sj: (dict(rows) if isinstance(rows, dict) else rows) for sj, rows in series.items()})
    # 지배주주 순이익은 공시마다 행 이름이 갈라져 있어 정식 행 하나로 모은다.
    fillParentProfit(out)
    last = str(periods[-1]) if periods else None
    partial = _PARTIAL_YEAR.fullmatch(last) if last else None
    if partial is None:
        if last and re.fullmatch(r"\d{4}", last):
            _bindFlowEvidence(out, series, _flowPeriods(int(last), 4))
        return out, {"basePeriod": last, "basis": "annual"}

    try:
        qSeries, qPeriods = _splitSeries(company._buildFinanceSeries(freq="Q"))
    except (ValueError, KeyError, AttributeError):
        qSeries, qPeriods = None, None
    expected = _flowPeriods(int(partial.group(1)), int(partial.group(2)))
    sameEnd = bool(qSeries) and bool(qPeriods) and list(qPeriods[-4:]) == expected
    evidenceSource = qSeries
    if sameEnd and isinstance(qSeries.get("IS"), dict):
        # 분기마다 다른 이름으로 들어온 지배주주 순이익을 한 행으로 모아야 4분기 합이 나온다.
        qSeries = {**qSeries, "IS": dict(qSeries["IS"])}
        fillParentProfit(qSeries)

    _replacePartialFlows(out, qSeries if sameEnd else None, len(qPeriods or []))
    if sameEnd:
        _bindFlowEvidence(out, evidenceSource, expected)
    else:
        out.flowBlockedReason = f"{last}까지 연속하는 4개 분기를 확인할 수 없습니다."

    return out, _partialYearBasis(out, periods, last)


def _quarterlySeries(company: Any) -> dict | None:
    """분기 시계열. pro-forma 와 과거 비율처럼 4분기씩 묶어 읽는 계산에 넘긴다."""
    try:
        series, _periods = _splitSeries(company._buildFinanceSeries(freq="Q"))
    except (ValueError, KeyError, AttributeError):
        return None
    return series or None


def _valuationSeries(company: Any) -> tuple[AnnualSeries | None, dict]:
    """가치평가 입력 시계열과 기준 기간. 회사마다 한 번 만들어 캐시한다."""
    cache = getattr(company, "_cache", None)
    if cache is not None and _VALUATION_SERIES_KEY in cache:
        return cache[_VALUATION_SERIES_KEY]
    result = _buildValuationSeries(company)
    if cache is not None:
        cache[_VALUATION_SERIES_KEY] = result
    return result


def _valuationBasis(company: Any) -> dict:
    """가치평가 입력의 기준 기간. {"basePeriod", "basis": "ttm"|"annual", "label"?, "reason"?}."""
    return dict(_valuationSeries(company)[1])


def _getSeriesAndShares(company: Any) -> tuple[dict | None, int | None, str]:
    """company에서 annual series, shares, currency 추출.

    series 는 ``AnnualSeries`` 다. 마지막 열이 결산 전 연도이면 손익과 현금흐름이
    최근 4분기 합(TTM)으로 교체되어 있다(`_buildValuationSeries`).
    """
    series, _basis = _valuationSeries(company)
    if series is None:
        return None, None, getattr(company, "currency", "KRW") or "KRW"

    # 예전에는 company.profile.sharesOutstanding 을 읽었다. profile 은 Company 표면에
    # 없어서 늘 건너뛰고 아래 시총 나누기 추정으로만 갔다. 공시된 주식수가 있으면 그것이
    # 먼저다.
    sharesInput = _getSharesOutstandingInput(company)
    shares = sharesInput["value"] if sharesInput else None
    # 평가 실행별 입력은 캐시된 연간 시계열을 변경하지 않고 함께 전달한다.
    series = copy(series)
    series.sharesInput = sharesInput
    series.valuationBasis = _basis

    if shares is None:
        price = _fetchPriceContext(company)
        if price and price.get("marketCap") and price.get("currentPrice"):
            mc = price["marketCap"]
            cp = price["currentPrice"]
            if mc > 0 and cp > 0:
                shares = int(mc / cp)

    currency = getattr(company, "currency", "KRW") or "KRW"
    return series, shares, currency
