"""재무 분석과 경기 분석이 공유하는 멀티플 분포와 구간 판정."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class MultipleBand:
    """멀티플 밴드. percentile 은 과거 값 가운데 현재보다 낮은 값의 비율(%)이다."""

    metric: str
    current: float
    mean: float
    std: float
    percentile: float
    zone: str
    zLabel: str
    median: float | None = None


_CHEAP_PERCENTILE = 16.0
_EXPENSIVE_PERCENTILE = 84.0


def calcMultipleBand(
    values: list[float],
    current: float,
    metric: str = "PER",
) -> MultipleBand | None:
    """멀티플 밴드. 과거 분포에서 현재 값의 순위 백분위와 저평가/적정/고평가 zone.

    Capabilities:
        과거 멀티플 시계열에서 평균·표준편차·중앙값을 산출하고, 과거 값 가운데 현재보다 낮은 값의
        비율을 백분위로 계산해 zone ("cheap" | "fair" | "expensive") 을 반환. 경계는 정규분포
        ±1σ 에 해당하는 16%와 84%다. PER · PBR · EV/EBITDA 동일 구조로 사용 가능. 0 이하·200
        이상 극단값은 자동 제외.

    Parameters
    ----------
    values : list[float]
        과거 멀티플 값 리스트. 유효값 ≥ 5 필요 (필터 후 기준).
    current : float
        현재 멀티플 값.
    metric : str, default "PER"
        멀티플 종류 ("PER" | "PBR" | "EV/EBITDA" 등). 결과 dict 의 metric 필드에 그대로 기록.

    Returns
    -------
    MultipleBand | None
        metric : str. 입력 그대로
        current : float. 현재값
        mean : float. 과거 평균
        std : float. 과거 표준편차
        percentile : float. 과거 값 가운데 현재보다 낮은 값의 비율 (%, 같은 값은 절반)
        zone : str. "cheap" (16% 미만) | "fair" | "expensive" (84% 초과)
        zLabel : str. "저평가" | "적정" | "고평가"
        median : float. 과거 중앙값
        유효값 < 5 이면 None.

    Raises
    ------
    없음.

    Example
    -------
    >>> hist = [12.3, 14.5, 11.8, 13.9, 15.2, 16.1, 12.0]
    >>> band = calcMultipleBand(hist, current=18.5, metric="PER")
    >>> band.zone, band.zLabel
    ('expensive', '고평가')

    Guide
    -----
    PER 은 이익이 0 에 가까운 분기에 수십~수백 배로 커져 평균과 표준편차가 함께 커진다. 정규분포
    z-score 로 판정하면 과거 최저 PER 도 '적정'이 된다(SK 2026Q3 PER 2.91 은 과거 35개 분기 가운데
    최저인데 평균 30.3, z -0.61). 그래서 판정은 순위 백분위로 하고 평균 대신 중앙값을 읽는다.
    극단값 (PER >= 200) 자동 제외는 적자 기업의 음수 PER 같은 노이즈 차단용.

    SeeAlso
    -------
    - ``dartlab.macro.cycles.macroCycle.classifyCycle`` : 매크로 국면 판정
    - ``dartlab.analysis.valuation.dcf`` : 절대가치 평가
    - See Also: 위와 동일

    When:
        과거 시계열 멀티플 분포 대비 현재 위치 답변 시.

    How:
        valid 필터 → mean/std/median → 현재보다 낮은 과거 값 비율 → 16%/84% 경계 zone.

    Requires
    --------
    - 과거 멀티플 시계열 ≥ 5 (필터 후 기준)
    - 시계열 단위 일관성 (TTM PER vs forward PER 혼용 금지)

    AIContext
    ---------
    "현재 PER 이 역사적으로 어느 수준" 답변에 사용. zone/zLabel/percentile 세 필드 묶음으로
    한 줄 답변. None 반환 시 "기간 부족" 으로 답변하고 다른 지표 (PBR/EV) 시도 권장.
    """
    # 유효값 필터 (0 이하, 극단값 제거)
    valid = [v for v in values if v is not None and 0 < v < 200]
    if len(valid) < 5:
        return None

    mean = sum(valid) / len(valid)
    variance = sum((v - mean) ** 2 for v in valid) / len(valid)
    std = math.sqrt(variance)
    ordered = sorted(valid)
    mid = len(ordered) // 2
    median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2

    # 순위 백분위: 과거 값 가운데 현재보다 낮은 값의 비율. 같은 값은 절반으로 센다.
    below = sum(1 for v in valid if v < current)
    same = sum(1 for v in valid if v == current)
    percentile = (below + same / 2) / len(valid) * 100

    # zone 판정: 정규분포 ±1σ 에 해당하는 16% 와 84%
    if percentile < _CHEAP_PERCENTILE:
        zone, zLabel = "cheap", "저평가"
    elif percentile > _EXPENSIVE_PERCENTILE:
        zone, zLabel = "expensive", "고평가"
    else:
        zone, zLabel = "fair", "적정"

    return MultipleBand(
        metric=metric,
        current=current,
        mean=round(mean, 2),
        std=round(std, 2),
        percentile=round(percentile, 1),
        zone=zone,
        zLabel=zLabel,
        median=round(median, 2),
    )
