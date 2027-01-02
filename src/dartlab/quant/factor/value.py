"""가치 팩터 — 진짜 PBR/PER/PSR 횡단면 z-score (Phase B1, 2026-04-24).

KR (Phase B1 정정): KRX OpenAPI ``MKTCAP`` 직접 사용 → 진짜 PBR/PER/PSR 산출.
US: 시총 미수집 → fallback book proxy (earningsToBook/salesToBook/bookToAsset).

학술 근거:
- Fama & French (1992, 2015): BM (book/market) value factor
- Lakonishok et al. (1994): Contrarian Investment
- Asness, Frazzini, Pedersen (2013): Value and Momentum Everywhere

진짜 가치 팩터:
- PBR (Price-to-Book) = marketCap / equity
- PER (Price-to-Earnings) = marketCap / netIncome
- PSR (Price-to-Sales) = marketCap / sales
- 낮을수록 (역수가 높을수록) value 강함 → earningsYield (=1/PER), bookYield (=1/PBR), salesYield (=1/PSR) z-score

이전 (2026-04-06 ~ 04-24) 은 시총 부재로 book proxy 만 — 이름은 value 지만 실제 수익성/효율성 복합.
이번 정정으로 KR 시장은 진짜 가치 팩터 작동.
"""

from __future__ import annotations

import logging

import polars as pl

from dartlab.core.market import resolveMarket
from dartlab.quant.factor.quality import _isFinancial
from dartlab.quant.screen.dataAccess import (
    extractAccount,
    extractReturnOnEquity,
    fetchOhlcv,
    loadScanParquet,
    ohlcvToArrays,
)
from dartlab.synth.scanBridge import extractAnnualConsolidated, isEdgarSchema

log = logging.getLogger(__name__)


_UNIVERSE_CACHE: dict[tuple[str, str], dict[str, list[float]]] = {}


def _fetchYearEndMarketcaps(market: str, year: str, *, asof: str | None = None) -> dict[str, float]:
    """연도말 시총 (KR 만 — KRX MKTCAP, US 는 빈 dict). factorBuild 와 동일 SSOT.

    Sprint 4 PR4 — asof default None → 기존 동작. bitemporal HF 활성 후 PIT 컷오프.
    """
    if market != "KR":
        return {}
    try:
        from dartlab.core.di import getQuantAccessor

        long_df = getQuantAccessor().fetchUniverseBulk(
            start=f"{year}-12-25", end=f"{year}-12-31", adjustment="raw", asof=asof
        )
        if long_df is None or long_df.is_empty():
            return {}
        latest = (
            long_df.sort("BAS_DD", descending=True).unique(subset=["ISU_CD"], keep="first").select(["ISU_CD", "MKTCAP"])
        )
        return {
            row["ISU_CD"]: float(row["MKTCAP"])
            for row in latest.iter_rows(named=True)
            if row.get("MKTCAP") and row["MKTCAP"] > 0
        }
    except Exception as exc:
        log.warning("valueFactor: 시총 fetch 실패 (year=%s): %s", year, type(exc).__name__)
        return {}


def _buildUniverse(market: str, year: str) -> dict[str, list[float]]:
    """전종목 단년도 value 지표 분포 (횡단면 z용).

    KR: 진짜 PBR/PER/PSR (시총 + DART 재무) + book proxy.
    US: book proxy 만 (시총 미수집).
    """
    cache_key = (market, year)
    if cache_key in _UNIVERSE_CACHE:
        return _UNIVERSE_CACHE[cache_key]

    lf = loadScanParquet("finance", market)
    if lf is None:
        return {}
    annual = extractAnnualConsolidated(lf).collect(engine="streaming")
    edgar = isEdgarSchema(annual)
    yearCol = "fy" if edgar else "bsns_year"
    year_val = int(year) if edgar else year
    snap = annual.filter(pl.col(yearCol) == year_val)
    if snap.is_empty():
        return {}

    market_caps = _fetchYearEndMarketcaps(market, year)

    out = {
        "earningsToBook": [],
        "salesToBook": [],
        "bookToAsset": [],
        # 진짜 가치 yield (낮을수록 좋은 PER/PBR/PSR 의 역수 — 큰 z-score = value)
        "earningsYield": [],  # = 1/PER = netIncome / marketCap
        "bookYield": [],  # = 1/PBR = equity / marketCap
        "salesYield": [],  # = 1/PSR = sales / marketCap
    }
    codes = snap.get_column("stockCode").unique().to_list()
    for code in codes:
        if not isinstance(code, str):
            continue
        if _isFinancial(code):
            continue
        stock = snap.filter(pl.col("stockCode") == code)
        equity = extractAccount(stock, "total_equity")
        assets = extractAccount(stock, "total_assets")
        ni = extractAccount(stock, "net_income")
        sales = extractAccount(stock, "sales")
        if not equity or equity <= 0:
            continue
        roe = extractReturnOnEquity(stock)
        if roe is not None:
            out["earningsToBook"].append(roe / 100)
        if sales is not None:
            out["salesToBook"].append(sales / equity)
        if assets and assets > 0:
            out["bookToAsset"].append(equity / assets)

        # 진짜 yield (시총 있을 때만)
        mc = market_caps.get(code)
        if mc and mc > 0:
            if ni is not None:
                out["earningsYield"].append(ni / mc)
            out["bookYield"].append(equity / mc)
            if sales is not None:
                out["salesYield"].append(sales / mc)

    _UNIVERSE_CACHE[cache_key] = out
    return out


def _zscore(value: float, allValues: list[float]) -> float:
    import numpy as np

    arr = np.array([v for v in allValues if v is not None])
    if len(arr) < 10:
        return 0.0
    mu = float(np.mean(arr))
    sigma = float(np.std(arr, ddof=1))
    if sigma == 0:
        return 0.0
    z = (value - mu) / sigma
    return float(max(-3, min(3, z)))


def _valueComponents(stockCode, market, yr, equity, assets, ni, sales, roe):
    components: dict = {}
    if roe is not None:
        components["earningsToBook"] = round(roe / 100, 4)
    if sales is not None:
        components["salesToBook"] = round(sales / equity, 4)
    if assets and assets > 0:
        components["bookToAsset"] = round(equity / assets, 4)

    # 시총 fetch (KR 만 — Phase B1)
    market_caps = _fetchYearEndMarketcaps(market, str(yr))
    mc = market_caps.get(stockCode)
    if mc and mc > 0:
        components["marketCap"] = round(float(mc), 0)
        components["pbr"] = round(mc / equity, 2) if equity > 0 else None
        if ni is not None and ni > 0:
            components["per"] = round(mc / ni, 2)
        if sales is not None and sales > 0:
            components["psr"] = round(mc / sales, 2)
        # yield (역수 — z-score 친화: 높을수록 value)
        if ni is not None:
            components["earningsYield"] = round(ni / mc, 4)
        components["bookYield"] = round(equity / mc, 4)
        if sales is not None:
            components["salesYield"] = round(sales / mc, 4)
    return components, mc


def _crossSectionValue(market, mc, components, universe):
    zs: list[float] = []
    # 진짜 yield 우선 (시총 있을 때) — KR 만
    has_real = market == "KR" and mc and mc > 0 and universe.get("bookYield")
    if has_real:
        if "earningsYield" in components and universe.get("earningsYield"):
            zs.append(_zscore(components["earningsYield"], universe["earningsYield"]))
        if "bookYield" in components and universe.get("bookYield"):
            zs.append(_zscore(components["bookYield"], universe["bookYield"]))
        if "salesYield" in components and universe.get("salesYield"):
            zs.append(_zscore(components["salesYield"], universe["salesYield"]))
    else:
        # fallback book proxy (US 또는 시총 미가용)
        if "earningsToBook" in components:
            zs.append(_zscore(components["earningsToBook"], universe["earningsToBook"]))
        if "salesToBook" in components:
            zs.append(_zscore(components["salesToBook"], universe["salesToBook"]))
        if "bookToAsset" in components:
            zs.append(_zscore(components["bookToAsset"], universe["bookToAsset"]))

    if zs:
        score = sum(zs) / len(zs)
    else:
        score = 0.0
    return score, has_real


def calcValue(stockCode: str, *, market: str = "auto", **kwargs) -> dict:
    """Value/yield 신호 — book-based 횡단면 z-score (PBR/PER 부재 폴백).

    Capabilities:
        시가총액 미보유 환경에서 가치 신호 산출 — earningsToBook (= ROE),
        salesToBook (= AssetTurnover proxy), bookToAsset (= 레버리지 역수)
        3 컴포넌트의 횡단면 z-score 합성 → valueScore + valueGrade (A~F).
        금융업은 자동 skip (가치 산식 부적절).

    Args:
        stockCode: 종목코드 (KR 6 자리) 또는 ticker (US).
        market: "KR" | "US" | "auto" (resolveMarket 분기).

    Returns:
        dict:
            - ``stockCode``/``market``/``year`` (str): 식별.
            - ``components`` (dict): earningsToBook/salesToBook/bookToAsset.
            - ``valueScore`` (float): 3 컴포넌트 z 합계.
            - ``valueGrade`` (str): A~F.
            - ``limitation`` (str): "시가총액 부재 — PBR/PER 미산출" 명시.
            - 또는 ``error`` (str): 데이터 부족 사유.

    Raises:
        없음 (모든 실패는 error 키로 반환).

    Example:
        >>> r = calcValue("005930")
        >>> r["components"]["earningsToBook"], r["valueGrade"]
        (0.18, 'B')

    Guide:
        ⚠️ PBR/PER/PSR 미산출 — 본 함수는 book-based 폴백. 정식 가치 평가는
        marketCap 도입 후 PBR/PER/EV-EBITDA 별도 트랙. valueScore 비교는
        동일 universe (KR↔US 혼용 금지). universe ≥ 1000 종목 확보 시점만
        z-score 신뢰.

    See Also:
        - ``calcQuality``: ROE/ROA/마진 횡단면 z
        - ``calcMomentum``: 가격 모멘텀 (12-1)
        - ``analysis.valuation.dFV``: DCF 기반 정밀 valuation

    When:
        시가총액 미보유 환경 가치 신호. PBR/PER 산출 전 1 차 폴백.

    How:
        finance.parquet 로드 → universe ≥ 1000 종목 연도 → earningsToBook +
        salesToBook + bookToAsset 3 컴포넌트 횡단면 z → 합산 → grade.

    Requires:
        scan finance parquet (KR/US 분리) + 연결 4 분기 데이터.

    AIContext:
        valueGrade 단독 인용 금지 — limitation note + universe 크기 함께.
        금융업은 sector="financial" + grade=None 반환 — 별도 trail 필요.

    LLM Specifications:
        AntiPatterns:
            - PBR/PER 라벨 인용 — 본 함수는 book-based, 시장가 아님.
            - KR/US universe 혼용 z 비교 — universe 분리 필수.
        OutputSchema:
            ``{stockCode, market, year, components: dict, valueScore: float,
              valueGrade: str, limitation: str}`` 또는 ``{..., error: str}``.
        Prerequisites:
            scan finance parquet 1000+ 종목 universe.
        Freshness:
            연간 (회계연도 기준).
        Dataflow:
            finance.parquet → extractAnnualConsolidated → universe 1000+ 연도
            선택 → 3 컴포넌트 → 횡단면 z → valueScore + grade.
        TargetMarkets: KR (DART 연결재무), US (EDGAR 10-K).
    """
    market = resolveMarket(stockCode, market)
    result: dict = {"stockCode": stockCode, "market": market}

    if _isFinancial(stockCode):
        result["sector"] = "financial"
        result["grade"] = None
        result["info"] = "금융업은 일반 가치 산식 부적절"
        return result

    lf = loadScanParquet("finance", market)
    if lf is None:
        return {**result, "error": "finance.parquet 없음"}

    try:
        snap = extractAnnualConsolidated(lf).collect(engine="streaming")
    except (pl.exceptions.ColumnNotFoundError, pl.exceptions.ComputeError) as e:
        return {**result, "error": str(e)}
    if snap.is_empty():
        return {**result, "error": "연결 4분기 데이터 없음"}

    edgar = isEdgarSchema(snap)
    yearCol = "fy" if edgar else "bsns_year"
    year_counts = snap.group_by(yearCol).len().sort(yearCol, descending=True)
    yr = None
    for row in year_counts.iter_rows(named=True):
        if row["len"] >= 1000:
            yr = row[yearCol]
            break
    if yr is None:
        return {**result, "error": "충분한 universe 연도 없음"}

    snapYr = snap.filter(pl.col(yearCol) == yr)
    stock = snapYr.filter(pl.col("stockCode") == stockCode)
    if stock.is_empty():
        # 회계연도 비표준 종목 (예: NVDA fy=2026, 1월결산) — 해당 종목의 최신 fy 로 fallback.
        company_years = snap.filter(pl.col("stockCode") == stockCode).select(yearCol).unique().to_series().to_list()
        if not company_years:
            return {**result, "error": f"{stockCode} scan parquet 데이터 없음"}
        yr = max(company_years)
        snapYr = snap.filter(pl.col(yearCol) == yr)
        stock = snapYr.filter(pl.col("stockCode") == stockCode)
        result["year"] = str(yr)
        if stock.is_empty():
            return {**result, "error": f"{yr} 데이터 없음"}

    equity = extractAccount(stock, "total_equity")
    assets = extractAccount(stock, "total_assets")
    ni = extractAccount(stock, "net_income")
    sales = extractAccount(stock, "sales")

    if not equity or equity <= 0:
        return {**result, "error": "자본총계 없음"}

    result["year"] = str(yr)
    components, mc = _valueComponents(stockCode, market, yr, equity, assets, ni, sales, extractReturnOnEquity(stock))

    # 가격 참고
    try:
        ohlcv = fetchOhlcv(stockCode)
        if ohlcv is not None and not ohlcv.is_empty():
            arr = ohlcvToArrays(ohlcv)
            if "close" in arr and len(arr["close"]) > 0:
                components["latestPrice"] = round(float(arr["close"][-1]), 2)
    except (ValueError, KeyError, OSError, AttributeError, IndexError):
        pass

    result["components"] = components

    universe = _buildUniverse(market, str(yr))

    score, has_real = _crossSectionValue(market, mc, components, universe)
    result["valueScore"] = round(float(score), 4)
    result["isRealValue"] = bool(has_real)

    if score >= 1.5:
        result["valueGrade"] = "deep_value"
    elif score >= 0.5:
        result["valueGrade"] = "value"
    elif score >= -0.5:
        result["valueGrade"] = "neutral"
    elif score >= -1.5:
        result["valueGrade"] = "growth"
    else:
        result["valueGrade"] = "expensive"

    result["notes"] = (
        "진짜 가치 팩터 (KRX 시총 기반 PBR/PER/PSR yield z-score)."
        if has_real
        else "fallback book proxy (시총 미가용). earningsToBook/salesToBook/bookToAsset z-score."
    )

    return result
