"""퀄리티 팩터 — Asness Quality Minus Junk 단순 복합.

학술 근거: Asness, Frazzini, Pedersen (2019) — Quality Minus Junk.

데이터: scan 프리빌드 finance.parquet 직접 읽기. analysis(L2) import 금지.

코드는 Asness 4축(profitability/growth/safety/payout) 중 profitability + safety만
구현. growth/payout은 추가 데이터(전기 비교, 배당)가 필요하여 후순위.

금융업(은행/보험/증권)은 부채 구조가 사업 본질이므로 grade 산출에서 제외하고
"finance" 태그만 부여한다.
"""

from __future__ import annotations

import logging

import polars as pl

from dartlab.core.market import resolveMarket
from dartlab.quant.screen.dataAccess import extractAccount, loadScanParquet
from dartlab.synth.scanBridge import extractAnnualConsolidated, isEdgarSchema

log = logging.getLogger(__name__)


# 금융업 종목코드 (KOSPI 주요) — 추후 sector 매핑으로 교체
_KR_FINANCIAL = {
    "105560",  # KB금융
    "055550",  # 신한금융
    "086790",  # 하나금융
    "316140",  # 우리금융
    "138930",  # BNK금융
    "024110",  # 기업은행
    "323410",  # 카카오뱅크
    "071050",  # 한국금융지주
    "030200",  # KT
    "000810",  # 삼성화재
    "032830",  # 삼성생명
    "088350",  # 한화생명
    "001450",  # 현대해상
    "005830",  # DB손해보험
    "006800",  # 미래에셋증권
    "016360",  # 삼성증권
    "039490",  # 키움증권
    "078930",  # GS
    "138040",  # 메리츠금융지주
    "029780",  # 삼성카드
}


def _isFinancial(stockCode: str) -> bool:
    return stockCode in _KR_FINANCIAL


def _crosssecZscore(value: float, allValues: list[float]) -> float:
    """횡단면 z-score (winsorized clip ±3)."""
    import numpy as np

    arr = np.array([v for v in allValues if v is not None and not np.isnan(v)])
    if len(arr) < 10:
        return 0.0
    mu = float(np.mean(arr))
    sigma = float(np.std(arr, ddof=1))
    if sigma == 0:
        return 0.0
    z = (value - mu) / sigma
    return float(max(-3, min(3, z)))


def _qualityMetrics(stock) -> dict:
    sales = extractAccount(stock, "sales")
    op = extractAccount(stock, "operating_profit")
    ni = extractAccount(stock, "net_income")
    assets = extractAccount(stock, "total_assets")
    debt = extractAccount(stock, "total_liabilities")
    equity = extractAccount(stock, "total_equity")

    metrics: dict = {}
    if sales and sales > 0 and op is not None:
        metrics["operatingMargin"] = round(op / sales * 100, 2)
    if assets and assets > 0 and ni is not None:
        metrics["ROA"] = round(ni / assets * 100, 2)
    if equity and equity > 0 and ni is not None:
        metrics["ROE"] = round(ni / equity * 100, 2)
    if assets and assets > 0 and debt is not None:
        metrics["debtRatio"] = round(debt / assets * 100, 2)
    return metrics


def calcQuality(stockCode: str, *, market: str = "auto", **kwargs) -> dict:
    """Asness 퀄리티 팩터 — 횡단면 z-score 기반 (QMJ).

    Capabilities:
        Asness/Frazzini/Pedersen (2019) "Quality Minus Junk" 팩터 구현.
        Profitability (ROA/GP/AssetTurnover) + Safety (저변동/저레버리지) +
        Payout (제외 — 시가총액 미보유). universe ≥ 1000 종목 횡단면 z 합성.
        금융업은 자동 skip (부채 구조가 사업 본질이라 일반 quality 산식 부적절).

    Args:
        stockCode: 종목코드 (KR 6 자리) 또는 ticker (US).
        market: "KR" | "US" | "auto".

    Returns:
        dict:
            - ``stockCode``/``market``/``year`` (str): 식별.
            - ``profitabilityZ``/``safetyZ`` (float): 컴포넌트 z.
            - ``qualityScore`` (float): 합성 z.
            - ``grade`` (str): A~F.
            - ``sector`` (str, optional): "financial" 시 grade=None.
            - 또는 ``error`` (str): 데이터 부족 사유.

    Raises:
        없음 (모든 실패는 error 키로 반환).

    Example:
        >>> r = calcQuality("005930")
        >>> r["qualityScore"], r["grade"]
        (1.45, 'A')

    Guide:
        QMJ 팩터는 장기 (10+ 년) 위험조정 초과수익 신호. 단일 회사 grade
        절대값보다 universe 분위 (백분위) 가 더 유용. universe 분리 (KR/US)
        엄수 — 시장 간 z 직접 비교 금지.

    See Also:
        - ``calcValue``: book-based 가치
        - ``calcMomentum``: 12-1 모멘텀
        - ``factor/_rolling`` (Phase 1.2): 시계열 z 향후

    When:
        Quant 팩터 평가 + 종목 스크리닝 quality 축 진입점.

    How:
        universe finance parquet 로드 → Profitability (ROA/GP/AssetTurnover) +
        Safety (low vol + low leverage) z-score → 합산 → grade A~F 매핑.

    Requires:
        scan finance parquet (KR/US) + ≥ 1000 종목 universe.

    AIContext:
        grade + qualityScore 분위 함께. profitabilityZ vs safetyZ 분리 인용
        가능 (수익성 강하나 안정성 약한 vs 반대).

    LLM Specifications:
        AntiPatterns:
            - KR/US universe 혼용 z 비교 — universe 분리 필수.
            - 금융업에 quality 인용 — grade=None 반환.
        OutputSchema:
            ``{stockCode, market, year, profitabilityZ: float, safetyZ: float,
              qualityScore: float, grade: str}``.
        Prerequisites:
            finance parquet universe ≥ 1000.
        Freshness:
            연간.
        Dataflow:
            finance.parquet → annual 연결 → universe 1000+ → metric 캐시 →
            본 종목 → 횡단면 z → qualityScore + grade.
        TargetMarkets: KR, US (universe 별도).
    """
    market = resolveMarket(stockCode, market)
    result: dict = {"stockCode": stockCode, "market": market}

    if _isFinancial(stockCode):
        result["sector"] = "financial"
        result["grade"] = None
        result["info"] = "금융업은 부채 구조가 사업 본질이라 일반 quality 산식 부적절"
        return result

    lf = loadScanParquet("finance", market)
    if lf is None:
        return {**result, "error": "finance.parquet 없음"}

    # 전체 universe 스냅샷 (연간 연결재무) — 횡단면 z 계산용
    try:
        snap = extractAnnualConsolidated(lf).collect(engine="streaming")
    except (pl.exceptions.ColumnNotFoundError, pl.exceptions.ComputeError) as e:
        return {**result, "error": str(e)}
    if snap.is_empty():
        return {**result, "error": "연결 4분기 데이터 없음"}

    edgar = isEdgarSchema(snap)
    yearCol = "fy" if edgar else "bsns_year"

    # 가장 최근 충분한 데이터를 가진 연도
    year_counts = snap.group_by(yearCol).len().sort(yearCol, descending=True)
    yr = None
    for row in year_counts.iter_rows(named=True):
        if row["len"] >= 1000:
            yr = row[yearCol]
            break
    if yr is None:
        return {**result, "error": "충분한 universe 연도 없음"}

    snapYr = snap.filter(pl.col(yearCol) == yr)
    result["year"] = str(yr)

    # universe metric 캐시 (연도별)
    universe_metrics = _getUniverseMetricsCached(market, str(yr))
    if universe_metrics is None:
        universe_metrics = _buildUniverseMetrics(snapYr)
        _setUniverseMetricsCached(market, str(yr), universe_metrics)

    # 단일 종목 추출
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
    metrics = _qualityMetrics(stock)

    result["metrics"] = metrics

    prof_zs = []
    if "operatingMargin" in metrics:
        prof_zs.append(_crosssecZscore(metrics["operatingMargin"], universe_metrics["operatingMargin"]))
    if "ROA" in metrics:
        prof_zs.append(_crosssecZscore(metrics["ROA"], universe_metrics["ROA"]))
    if "ROE" in metrics:
        prof_zs.append(_crosssecZscore(metrics["ROE"], universe_metrics["ROE"]))

    if prof_zs:
        prof_z = sum(prof_zs) / len(prof_zs)
    else:
        prof_z = 0.0

    safety_z = 0.0
    if "debtRatio" in metrics:
        # 부채 낮을수록 안전 → z의 부호 반전
        raw = _crosssecZscore(metrics["debtRatio"], universe_metrics["debtRatio"])
        safety_z = -raw

    composite = prof_z * 0.6 + safety_z * 0.4
    result["profitabilityZ"] = round(float(prof_z), 4)
    result["safetyZ"] = round(float(safety_z), 4)
    result["qualityScore"] = round(float(composite), 4)

    if composite >= 1.5:
        result["grade"] = "A"
    elif composite >= 0.5:
        result["grade"] = "B"
    elif composite >= -0.5:
        result["grade"] = "C"
    elif composite >= -1.5:
        result["grade"] = "D"
    else:
        result["grade"] = "F"

    return result


_UNIVERSE_CACHE: dict[tuple[str, str], dict[str, list[float]]] = {}


def _getUniverseMetricsCached(market: str, year: str):
    return _UNIVERSE_CACHE.get((market, year))


def _setUniverseMetricsCached(market: str, year: str, metrics):
    _UNIVERSE_CACHE[(market, year)] = metrics


def _buildUniverseMetrics(snapYr: pl.DataFrame) -> dict[str, list[float]]:
    """연도 스냅샷에서 모든 종목의 4지표 분포 빌드."""
    result: dict[str, list[float]] = {
        "operatingMargin": [],
        "ROA": [],
        "ROE": [],
        "debtRatio": [],
    }
    codes = snapYr.get_column("stockCode").unique().to_list()
    for code in codes:
        if not isinstance(code, str):
            continue
        if _isFinancial(code):
            continue
        stock = snapYr.filter(pl.col("stockCode") == code)
        sales = extractAccount(stock, "sales")
        op = extractAccount(stock, "operating_profit")
        ni = extractAccount(stock, "net_income")
        assets = extractAccount(stock, "total_assets")
        debt = extractAccount(stock, "total_liabilities")
        equity = extractAccount(stock, "total_equity")

        if sales and sales > 0 and op is not None:
            result["operatingMargin"].append(op / sales * 100)
        if assets and assets > 0 and ni is not None:
            result["ROA"].append(ni / assets * 100)
        if equity and equity > 0 and ni is not None:
            result["ROE"].append(ni / equity * 100)
        if assets and assets > 0 and debt is not None:
            result["debtRatio"].append(debt / assets * 100)
    return result
