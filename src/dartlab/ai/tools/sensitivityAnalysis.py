"""SensitivityAnalysis — DCF parameter grid (WACC × growth) → heatmap matrix.

보고서와 동일한 평가 함수에서 각 축을 독립적으로 적용한다.

신뢰도 30 (forecast method) — DCF 가정 다중 누적.

graph 회귀 방지: agent.py 본체·노드 추가 0. LLM 자율 호출 도구.
"""

from __future__ import annotations

import math
from typing import Any

from dartlab.ai.contracts import Ref
from dartlab.core.confidence import baseScore
from dartlab.core.market import detectMarket

from .companyResolve import resolveCompanyOrNone
from .dcfValuationTool import _valuationRefPrefix
from .types import ToolResult

_DEFAULT_WACC_RANGE = (8.0, 12.0, 5)  # min, max, steps
_DEFAULT_GROWTH_RANGE = (1.0, 5.0, 5)
_MAX_GRID_CELLS = 49  # 안전 상한 (7x7)


def _buildAxisValues(low: float, high: float, steps: int) -> list[float]:
    """linear 격자 — (low, high, steps) → list[float]. steps=1 → [low] 단일."""
    if steps <= 1:
        return [low]
    out: list[float] = []
    delta = (high - low) / (steps - 1)
    for i in range(steps):
        out.append(high if i == steps - 1 else low + i * delta)
    return out


def sensitivityAnalysis(
    stockCode: str = "",
    waccRange: list[float] | tuple[float, float, int] | None = None,
    growthRange: list[float] | tuple[float, float, int] | None = None,
    projectionYears: int = 5,
    basePeriod: str | None = None,
) -> ToolResult:
    """DCF parameter grid 민감도 분석 — WACC × terminalGrowth NxM 매트릭스.

    Capabilities:
        calcSensitivity 반복 호출 (grid) → 각 셀 perShareValue. heatmap-friendly
        matrix 반환. WACC 8~12% × growth 1~5% 5x5 기본 (25 셀).

    Parameters
    ----------
    stockCode : str
        6 자리 KR 또는 US ticker. 필수.
    basePeriod : str | None
        과거 공시와 시세의 가용 시점을 검증할 수 없으면 계산을 보류한다.
    waccRange : list[float] | None
        [min, max, steps] (예: [8.0, 12.0, 5]). 기본 [8.0, 12.0, 5].
    growthRange : list[float] | None
        [min, max, steps] (예: [1.0, 5.0, 5]). 기본 [1.0, 5.0, 5].
    projectionYears : int
        초기 고성장 구간 (년). 기본 5.

    Returns
    -------
    ToolResult
        - data.waccValues : list[float]
        - data.growthValues : list[float]
        - data.matrix : list[list[float|None]] — [waccIdx][growthIdx] perShare
        - data.baseAssumption : {fcf, netDebt, shares}
        - data.confidence : 30 (forecast method)
        - refs : tableRef (matrix + axes)

    Example
    -------
        SensitivityAnalysis(stockCode="005930",
                            waccRange=[8.0, 12.0, 5],
                            growthRange=[0.0, 4.0, 5])

    Raises
    ------
    없음 — 모든 실패 ToolResult(ok=False, error=...). 셀 계산 실패는 None 으로 채움.

    Guide
    -----
        grid cells > 49 (7x7) 자동 truncate — multiStageDcf 호출 비용 가드. 셀 1 개당
        다단 phase DCF 1 회 (~수십 ms).

    SeeAlso
    -------
        - DCFValuation : 단일 시나리오 가치평가
        - calcSensitivity : 본 도구가 호출하는 본체
        - dcf.dcfValuation : DCFValuation 도구가 호출

    Requires
    --------
        DART/EDGAR 사전 다운로드. company.finance.timeseries 정상 추출.

    AIContext
    ---------
        "WACC 민감도", "할인율 변화", "성장률 민감도", "민감도 매트릭스" 류 질문에
        본 도구 호출. waccRange/growthRange 사용자 명시 시 그대로.

    LLM Specifications
    ------------------
        AntiPatterns:
            - waccRange=[12, 8, 5] (역순) — auto-fix.
            - steps > 7 — _MAX_GRID_CELLS=49 cap (자동 truncate).
        OutputSchema:
            matrix[waccIdx][growthIdx] = perShare (float|None).
        Prerequisites:
            DART/EDGAR 사전 다운로드.
        Freshness:
            분기 결산 발표 후 갱신.
        Dataflow:
            stockCode → Company → series + sectorParams → grid loop
            (DCF × NxM) → matrix.
        TargetMarkets:
            KR (DART) · US (EDGAR).
    """
    from dartlab.analysis.financial.valuation import calcSensitivity

    if not stockCode:
        return ToolResult(False, "stockCode 필수.", error="missing_stock_code")

    company = resolveCompanyOrNone(stockCode)
    if company is None:
        return ToolResult(False, f"company_not_resolved: {stockCode}", error="company_not_resolved")

    if not isinstance(projectionYears, int) or isinstance(projectionYears, bool) or projectionYears < 1:
        return ToolResult(False, "전망 연수는 양의 정수여야 합니다.", error="invalid_projection_years")
    warnings_acc: list[str] = []

    def _normRange(raw: Any, default: tuple[float, float, int], axis: str) -> tuple[float, float, int]:
        if raw is None:
            return default
        if not isinstance(raw, (list, tuple)) or len(raw) != 3:
            raise ValueError
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in raw):
            raise ValueError
        lo, hi, count = raw
        if int(count) != count:
            raise ValueError
        steps = max(1, min(int(count), math.isqrt(_MAX_GRID_CELLS)))
        if lo > hi:
            warnings_acc.append(f"{axis} 역순 범위를 오름차순으로 정렬했습니다.")
            lo, hi = hi, lo
        if steps != count:
            warnings_acc.append(f"{axis} 요청 {count}개를 {steps}개로 제한했습니다.")
        return float(lo), float(hi), steps

    try:
        waccLo, waccHi, waccSteps = _normRange(waccRange, _DEFAULT_WACC_RANGE, "WACC")
        growthLo, growthHi, growthSteps = _normRange(growthRange, _DEFAULT_GROWTH_RANGE, "영구성장률")
    except (TypeError, ValueError, OverflowError):
        return ToolResult(False, "축별 최솟값·최댓값과 정수 간격 수를 확인하세요.", error="invalid_range")
    waccValues = _buildAxisValues(waccLo, waccHi, waccSteps)
    growthValues = _buildAxisValues(growthLo, growthHi, growthSteps)
    try:
        result = calcSensitivity(
            company,
            basePeriod=basePeriod,
            waccValues=waccValues,
            growthValues=growthValues,
            projectionYears=projectionYears,
        )
    except (ArithmeticError, AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return ToolResult(False, f"민감도 계산 실패 ({type(exc).__name__})", error="base_fcf_failed")
    if not result:
        return ToolResult(False, f"평가 자료 부족: {stockCode}", error="series_unavailable")
    basis = result.get("basis") or {}
    sourcePeriod = basis.get("basePeriod")
    grid = _checkedGrid(result, waccValues, growthValues)
    if isinstance(grid, ToolResult):
        return grid
    matrix, excluded = grid

    confidence = baseScore("forecast")
    corpName = str(getattr(company, "corpName", None) or "")
    unit = result.get("currency") or ("KRW" if detectMarket(stockCode) == "KR" else "USD")

    payload: dict[str, Any] = {
        "stockCode": stockCode,
        "corpName": corpName,
        "waccValues": waccValues,
        "growthValues": growthValues,
        "matrix": matrix,
        "basis": basis,
        "status": result.get("status"),
        "blockedReason": result.get("blockedReason"),
        "baseValue": result.get("baseValue"),
        "excluded": excluded,
        "requested": {"waccRange": waccRange, "growthRange": growthRange},
        "baseAssumption": {
            "baseFcf": basis.get("baseFcf"),
            "netDebt": basis.get("netDebt"),
            "shares": basis.get("shares"),
            "projectionYears": projectionYears,
            "sectorParamsSource": basis.get("sectorParamsSource"),
        },
        "unit": unit,
        "warnings": warnings_acc,
        "confidence": confidence,
        "confidenceMethod": "forecast",
        "period": sourcePeriod,
        "sourcePeriods": {"valuation": sourcePeriod},
    }

    prefix = _valuationRefPrefix(
        "sensitivity",
        stockCode,
        waccRange is not None or growthRange is not None or projectionYears != 5,
        sourcePeriod,
        projectionYears,
        waccValues,
        growthValues,
        matrix,
    )
    refs: list[Ref] = [
        Ref(
            id=f"{prefix}:matrix",
            kind="tableRef",
            title=f"{corpName or stockCode} DCF 민감도 {waccSteps}x{growthSteps}",
            source="sensitivityAnalysis",
            payload=payload,
        )
    ]
    low, high = _valueRange(matrix)
    for suffix, title, value in (("min", "최솟값", low), ("max", "최댓값", high)):
        refs.append(
            Ref(
                id=f"{prefix}:{suffix}",
                kind="valueRef",
                title=f"{corpName or stockCode} 민감도 {title}",
                source=f"{prefix}:matrix",
                payload={
                    "stockCode": stockCode,
                    "period": sourcePeriod,
                    "metric": f"sensitivity{suffix.title()}",
                    "value": value,
                    "unit": unit,
                },
            )
        )
    if sourcePeriod:
        refs.append(
            Ref(
                id=f"{prefix}:date:{sourcePeriod}",
                kind="dateRef",
                title=f"{corpName or stockCode} 민감도 기준시점",
                source=f"{prefix}:matrix",
                payload={"stockCode": stockCode, "period": sourcePeriod},
            )
        )
    refs.append(
        Ref(
            id=f"{prefix}:execution",
            kind="executionRef",
            title=f"{corpName or stockCode} 민감도 실행 영수증",
            source="sensitivityAnalysis",
            payload={"stockCode": stockCode, "period": sourcePeriod, "status": "complete"},
        )
    )
    summary_parts = [f"{corpName or stockCode} 민감도 {waccSteps}x{growthSteps}"]
    if excluded:
        summary_parts.append(f"제외 {len(excluded)}개")
    summary_parts.append(f"range={low:,.0f}~{high:,.0f}")
    summary_parts.append(f"WACC {waccLo:.1f}~{waccHi:.1f}%")
    summary_parts.append(f"g {growthLo:.1f}~{growthHi:.1f}%")

    return ToolResult(True, " · ".join(summary_parts), refs=refs, data=payload)


def _valueRange(matrix: list[list[float | None]]) -> tuple[float, float]:
    """좌표 검증을 완료한 표에서 유효한 셀의 범위를 계산한다."""
    values = [value for row in matrix for value in row if value is not None]
    return min(values), max(values)


def _checkedGrid(
    result: dict, waccValues: list[float], growthValues: list[float]
) -> tuple[list[list[float | None]], list[dict]] | ToolResult:
    """행과 열의 입력값이 일치하는지 확인하고 제외한 좌표를 보존한다."""
    waccSteps, growthSteps = len(waccValues), len(growthValues)
    matrix: list[list[float | None]] = [[None] * growthSteps for _ in waccValues]
    excluded = []
    seen: set[tuple[int, int]] = set()
    for cell in result.get("grid") or []:
        i, j = cell["row"], cell["col"]
        if (
            (i, j) in seen
            or not (0 <= i < waccSteps and 0 <= j < growthSteps)
            or (cell["wacc"], cell["terminalGrowth"]) != (waccValues[i], growthValues[j])
        ):
            return ToolResult(False, "평가 좌표가 요청과 다릅니다.", error="grid_mismatch")
        seen.add((i, j))
        matrix[i][j] = cell.get("perShareValue")
        if matrix[i][j] is None:
            excluded.append({"row": i, "col": j, "reason": cell.get("blockedReason") or "주당 가치 산출 불가"})
    if not seen or len(seen) == len(excluded):
        return ToolResult(
            False,
            result.get("blockedReason") or "계산 가능한 민감도 셀이 없습니다.",
            error="base_fcf_failed",
            data={
                "basis": result.get("basis") or {},
                "excluded": excluded,
                "status": "blocked",
                "blockedReason": result.get("blockedReason"),
            },
        )
    if len(seen) != waccSteps * growthSteps:
        return ToolResult(False, "평가 좌표가 누락됐습니다.", error="grid_mismatch")

    return matrix, excluded


__all__ = ["sensitivityAnalysis"]
