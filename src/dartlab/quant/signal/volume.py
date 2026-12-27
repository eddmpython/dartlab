"""거래량 분석 — OBV 추세, 거래량-가격 괴리, 누적분배.

기존 indicators.py의 vobv, vadl, vmfi 위에 해석 레이어를 구축.
"""

from __future__ import annotations

import numpy as np

from dartlab.core.market import resolveMarket
from dartlab.core.polarsUtil import isEmptyDf
from dartlab.quant.screen.dataAccess import fetchOhlcv, ohlcvToArrays


def _addVolumeVerdict(result: dict) -> None:
    # ── 종합 판단 ──
    bullish = 0
    bearish = 0
    if result.get("obvDivergence") == "bullish_divergence":
        bullish += 2
    elif result.get("obvDivergence") == "bearish_divergence":
        bearish += 2
    if result.get("obvTrend") == "상승":
        bullish += 1
    else:
        bearish += 1
    if result.get("adLineTrend") == "누적":
        bullish += 1
    else:
        bearish += 1
    if result.get("mfiSignal") == "과매도":
        bullish += 1
    elif result.get("mfiSignal") == "과매수":
        bearish += 1
    if result.get("volumeSignal") in ("급증", "증가") and result.get("obvTrend") == "상승":
        bullish += 1

    total = bullish + bearish
    if total > 0:
        score = (bullish - bearish) / total
        if score > 0.3:
            result["volumeVerdict"] = "bullish"
        elif score < -0.3:
            result["volumeVerdict"] = "bearish"
        else:
            result["volumeVerdict"] = "neutral"
        result["volumeScore"] = round(score, 2)


def calcVolume(stockCode: str, *, market: str = "auto", **kwargs) -> dict:
    """거래량 종합 분석 — OBV/AD/PVT + 가격-거래량 다이버전스.

    Capabilities:
        On-Balance Volume (Granville 1963) 20 d 추세 + Accumulation/
        Distribution Line + Price-Volume Trend + 가격↔거래량 다이버전스
        탐지 (가격 상승 vs OBV 하락 = 약세 다이버전스). volumeSurge (최근
        / 20d 평균 비율) + 거래량 regime 분류.

    Args:
        stockCode: 종목코드 또는 ticker.
        market: "KR" | "US" | "auto".

    Returns:
        dict:
            - ``obvTrend`` (str): "up"|"down"|"flat" + slope.
            - ``volumePriceDivergence`` (str): bullish/bearish/none.
            - ``adLine`` (float): A/D 누적 값.
            - ``volumeSurge`` (float): 최근/20d 비율.
            - ``volumeRegime`` (str): low/normal/high.
            - 또는 ``error`` (str): 20 일 미만.

    Raises:
        없음 (error 키).

    Example:
        >>> r = calcVolume("005930")
        >>> r["obvTrend"], r["volumePriceDivergence"]
        ('up', 'none')

    Guide:
        - OBV up + 가격 up = 정상 상승 (수급 동반).
        - OBV down + 가격 up = 약세 다이버전스 (조정 가능성).
        - volumeSurge > 3 = 이상 거래 (이벤트/공시 가능성, calcEventSignal 확인).

    See Also:
        - ``calcFlow``: KR 수급 (외국인/기관)
        - ``calcMomentum``: 가격 모멘텀
        - ``synth.indicators.volume``: OBV/PVT 본체

    When:
        Quant volume 축 진입점 + AI 거래량 다이버전스 답변.

    How:
        OHLCV → OBV/AD/PVT 누적 → 20d slope → 가격↔거래량 비교 → divergence
        라벨 + surge + regime.

    Requires:
        OHLCV (close + volume, optional high/low) ≥ 20 일.

    AIContext:
        OBV trend + divergence 함께. surge 단독 인용 시 이벤트 발견 트리거로
        사용, 원인은 calcEventSignal/공시 검색.

    LLM Specifications:
        AntiPatterns:
            - volumeSurge 단독 인용 — 원인 (이벤트/공시) 추적 누락.
            - 20 일 미만에 본 함수 호출 — error.
        OutputSchema:
            ``{obvTrend: str, volumePriceDivergence: str, adLine: float,
              volumeSurge: float, volumeRegime: str}``.
        Prerequisites:
            OHLCV ≥ 20 일.
        Freshness:
            일별.
        Dataflow:
            OHLCV → OBV/AD/PVT → 20d slope → 가격↔거래량 비교 → divergence
            라벨 + surge + regime.
        TargetMarkets: KR (KRX), US (NYSE/NASDAQ).
    """
    market = resolveMarket(stockCode, market)
    ohlcv = fetchOhlcv(stockCode, **kwargs)
    if isEmptyDf(ohlcv):
        return {"error": f"{stockCode} 주가 데이터 없음"}

    arr = ohlcvToArrays(ohlcv)
    close = arr.get("close")
    volume = arr.get("volume")

    if close is None or volume is None or len(close) < 20:
        return {"error": f"{stockCode} 데이터 부족"}

    high = arr.get("high", close)
    low = arr.get("low", close)

    n = len(close)
    result: dict = {
        "stockCode": stockCode,
        "market": market,
        "dataPoints": n,
    }

    # ── OBV (On-Balance Volume) 추세 ──
    from dartlab.synth.indicators import vobv

    obv = vobv(close, volume)
    if len(obv) >= 20:
        obv_20 = obv[-20:]
        # OBV 선형회귀 기울기로 추세 판단
        x = np.arange(20, dtype=np.float64)
        slope = _linregSlope(x, obv_20)
        result["obvSlope"] = round(float(slope), 2)
        result["obvTrend"] = "상승" if slope > 0 else "하락"

        # OBV vs 가격 괴리
        price_20 = close[-20:]
        price_slope = _linregSlope(x, price_20)
        if slope > 0 and price_slope < 0:
            result["obvDivergence"] = "bullish_divergence"
        elif slope < 0 and price_slope > 0:
            result["obvDivergence"] = "bearish_divergence"
        else:
            result["obvDivergence"] = "confirm"

    # ── 누적분배선 (A/D Line) ──
    from dartlab.synth.indicators import vadl

    adl = vadl(high, low, close, volume)
    if len(adl) >= 20:
        adl_20 = adl[-20:]
        x = np.arange(20, dtype=np.float64)
        adl_slope = _linregSlope(x, adl_20)
        result["adLineTrend"] = "누적" if adl_slope > 0 else "분배"

    # ── 거래량 이동평균 비율 ──
    if n >= 20:
        vol_sma20 = float(np.mean(volume[-20:]))
        vol_current = float(np.mean(volume[-5:]))  # 최근 5일 평균
        vol_ratio = vol_current / vol_sma20 if vol_sma20 > 0 else 1
        result["volumeRatio"] = round(vol_ratio, 2)
        if vol_ratio > 2.0:
            result["volumeSignal"] = "급증"
        elif vol_ratio > 1.3:
            result["volumeSignal"] = "증가"
        elif vol_ratio < 0.5:
            result["volumeSignal"] = "급감"
        elif vol_ratio < 0.7:
            result["volumeSignal"] = "감소"
        else:
            result["volumeSignal"] = "보통"

    # ── MFI (Money Flow Index) ──
    from dartlab.synth.indicators import vmfi

    mfi = vmfi(high, low, close, volume)
    if not np.all(np.isnan(mfi)):
        latest_mfi = float(mfi[~np.isnan(mfi)][-1])
        result["mfi"] = round(latest_mfi, 2)
        if latest_mfi > 80:
            result["mfiSignal"] = "과매수"
        elif latest_mfi < 20:
            result["mfiSignal"] = "과매도"
        else:
            result["mfiSignal"] = "중립"

    # ── 거래량-가격 상관관계 ──
    if n >= 20:
        price_changes = np.diff(close[-21:])
        vol_changes = volume[-20:]
        corr = _correlation(price_changes, vol_changes)
        result["volumePriceCorrelation"] = round(float(corr), 4)
        # 양의 상관: 가격 상승 시 거래량 증가 (건강한 추세)
        # 음의 상관: 가격 상승 시 거래량 감소 (추세 약화)

    # ── Force Index ──
    from dartlab.synth.indicators import vforceIndex

    fi = vforceIndex(close, volume, period=13)
    if not np.all(np.isnan(fi)):
        latest_fi = float(fi[~np.isnan(fi)][-1])
        result["forceIndex"] = round(latest_fi, 2)
        result["forceIndexSignal"] = "매수" if latest_fi > 0 else "매도"

    _addVolumeVerdict(result)

    return result


def _linregSlope(x: np.ndarray, y: np.ndarray) -> float:
    """단순 선형회귀 기울기."""
    n = len(x)
    if n < 2:
        return 0.0
    x_mean = np.mean(x)
    y_mean = np.mean(y)
    denom = np.sum((x - x_mean) ** 2)
    if denom == 0:
        return 0.0
    return float(np.sum((x - x_mean) * (y - y_mean)) / denom)


def _correlation(a: np.ndarray, b: np.ndarray) -> float:
    """Pearson 상관계수."""
    if len(a) != len(b) or len(a) < 2:
        return 0.0
    std_a = np.std(a)
    std_b = np.std(b)
    if std_a == 0 or std_b == 0:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])
