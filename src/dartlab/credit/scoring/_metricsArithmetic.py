"""credit/scoring/metrics 작은 헬퍼: 안전 나눗셈·변동계수·평가 기간·12개월 합산.

credit/scoring/metrics.py 가 999 줄 god module 이라 작은 헬퍼 분리.
identity 보존을 위해 metrics.py 가 본 모듈에서 re-export 한다.

함수:
- _div(a, b, pct): 안전 나눗셈 (None/0 가드, 절대값 분모)
- _cv(values): 변동계수 (CV % = std / |mean| × 100)
- _assessmentCols(periods, totalAssets, basePeriod): 최신 분기말과 그 앞의 결산 연도
- _flowAt(flowData, col): 연도는 연간 금액, 분기는 그 분기까지 12개월 금액
- _getRatios(company): company._finance.ratios 안전 접근

``_getRatios`` 본체는 L1.5 ``synth.companyAccess.ratiosOf`` 로 내려갔다. analysis 의
자본구조 축이 같은 세 줄을 따로 갖고 있었는데 L2 형제끼리는 import 하지 못하기 때문이다.
여기서는 기존 re-export 경로를 지키려고 옛 이름으로 받아 둔다.
"""

from __future__ import annotations

from dartlab.core.utils.helpers import annualColsFromPeriods
from dartlab.synth.companyAccess import ratiosOf as _getRatios


def _div(a, b, pct: bool = False) -> float | None:
    """안전한 나눗셈 (None / 0 가드)."""
    if a is None or b is None or b == 0:
        return None
    result = a / abs(b)
    if pct:
        result *= 100
    return round(result, 2)


def _positiveBaseRatio(value, base, pct: bool = False) -> float | None:
    """분모가 양수일 때만 신용 지표를 계산한다."""
    return _div(value, base, pct=pct) if base is not None and base > 0 else None


def _cv(values: list) -> float | None:
    """변동계수 (Coefficient of Variation) = 표준편차 / |평균| × 100.

    이익 변동성, 마진 안정성 등 시계열의 상대적 흩어짐을 측정.
    유효 값 < 3 또는 평균 0 → None.
    """
    nums = [v for v in values if v is not None]
    if len(nums) < 3:
        return None
    mean = sum(nums) / len(nums)
    if mean == 0:
        return None
    variance = sum((x - mean) ** 2 for x in nums) / len(nums)
    return round((variance**0.5) / abs(mean) * 100, 2)


def _assessmentCols(periods: list[str], totalAssets: dict, basePeriod: str | None = None) -> list[str]:
    cols = annualColsFromPeriods(periods, basePeriod, 9)
    if not cols or "Q" in cols[0] or f"{cols[0]}Q4" in periods:
        return cols
    quarters = sorted((p for p in periods if p.startswith(f"{cols[0]}Q")), reverse=True)
    latest = next((q for q in quarters if totalAssets.get(q) is not None), None)
    return cols if latest is None else [latest, *cols[1:]]


def _flowAt(flowData: dict, col: str) -> float | None:
    if "Q" not in col:
        return flowData.get(col)
    end = int(col[:4]) * 4 + int(col[-1]) - 1
    values = [v for i in range(end - 3, end + 1) if (v := flowData.get(f"{i // 4}Q{i % 4 + 1}")) is not None]
    return sum(values) if len(values) == 4 else None


__all__ = [
    "_assessmentCols",
    "_cv",
    "_div",
    "_flowAt",
    "_getRatios",
]
