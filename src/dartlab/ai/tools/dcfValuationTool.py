"""보고서와 동일한 평가 함수로 DCF 시나리오를 조회한다."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from dartlab.ai.contracts import Ref
from dartlab.core.confidence import baseScore
from dartlab.core.market import detectMarket

from .companyResolve import resolveCompanyOrNone
from .types import ToolResult


def _valuationRefPrefix(tool: str, stockCode: str, custom: bool, *inputs: Any) -> str:
    """기본 조회의 인용 ID는 유지하고 다른 평가 조건은 별도 표와 값으로 보존한다."""
    prefix = f"{tool}:{stockCode}"
    if not custom:
        return prefix
    encoded = json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"{prefix}:{hashlib.blake2b(encoded, digest_size=10).hexdigest()}"


def _scenarioDict(dcf: Any, name: str) -> dict[str, Any]:
    """DCFResult → 시나리오 요약 dict (8 키)."""
    fields = (
        "discountRate",
        "growthRateInitial",
        "terminalGrowth",
        "enterpriseValue",
        "equityValue",
        "perShareValue",
        "marginOfSafety",
    )
    return {"scenario": name, **{k: dcf.get(k) if isinstance(dcf, dict) else getattr(dcf, k, None) for k in fields}}


def dcfValuationTool(
    stockCode: str = "",
    wacc: float | None = None,
    terminalGrowthRate: float | None = None,
    projectionYears: int = 5,
    scenarios: list[str] | None = None,
    basePeriod: str | None = None,
) -> ToolResult:
    """단일 종목 DCF 내재가치 — bear/base/bull 3 시나리오.

    Capabilities:
        Damodaran 2-stage DCF (FCF 5 년 명시적 + Gordon terminal) 를 3 시나리오
        (bear/base/bull) 로 계산해 내재가치 밴드 + marginOfSafety 산출. LLM 이
        매번 RunPython 으로 ad-hoc DCF 코드 작성하던 회귀 차단 (token 30% 절감).

    Parameters
    ----------
    stockCode : str
        종목 코드 (6 자리 KR 또는 US ticker). 필수.
    wacc : float | None
        할인율 (%). None 시 보고서와 같은 회사 할인율(``resolveCompanyWacc``), 그것도 없으면
        sectorParams.discountRate.
    terminalGrowthRate : float | None
        영구성장률 (%). None 시 ``min(sectorGrowth, 3.0)``.
    projectionYears : int
        초기 고성장 구간 (년). 기본 5.
    basePeriod : str | None
        과거 시점의 공시와 시세를 고정할 수 없으면 해당 평가를 보류한다.
    scenarios : list[str] | None
        ``["bear", "base", "bull"]`` 중 선택. 기본 전체.

    Returns
    -------
    ToolResult
        - data.scenarios : dict[name → 8 키 요약]
        - data.assumptions : waccBase / terminalGrowthRateBase / projectionYears / shares / sectorLabel
        - data.confidence : 30 (dcf method)
        - refs : ``valueRef`` × N + ``tableRef`` (시나리오 매트릭스)

    Raises
    ------
    없음 — 모든 실패 경로는 ``ToolResult(ok=False, error=...)`` 로 반환.
    Company 생성/시계열 추출/DCF 계산 실패는 error 라벨 분기 (missing_stock_code /
    company_not_resolved / series_unavailable / dcf_all_failed).

    Example
    -------
        DCFValuation(stockCode="005930")
        DCFValuation(stockCode="AAPL", wacc=9.0, terminalGrowthRate=2.5)

    Guide
    -----
        재무 입력이 없으면 series_unavailable 오류를 반환한다. 유통 보통주 수가
        없으면 perShareValue None — equityValue 만 활용.

    SeeAlso
    -------
        - analysis.financial.valuation.calcDcf : 보고서 공통 계산
        - analysis.forecast._forecastScenario : 동일 패턴 base/bull/bear
        - SensitivityAnalysis tool : WACC × growth grid

    Requires
    --------
        공통 평가 입력의 BS, IS, CF와 주식총수 공시.

    AIContext
    ---------
        개별 DCF 평가를 요청할 때 호출한다. 종합 적정가 판정은 dFV를 사용한다.

    LLM Specifications
    ------------------
        AntiPatterns:
            - 할인율이 0 이하이거나 영구성장률이 할인율 이상이면 오류를 반환한다.
            - scenarios=[] — 빈 list 시 base 만 fallback.
        OutputSchema:
            scenarios[name] = {scenario, discountRate, growthRateInitial,
            terminalGrowth, enterpriseValue, equityValue, perShareValue,
            marginOfSafety}.
        Prerequisites:
            DART/EDGAR 사전 다운로드 (자동). finance.timeseries 비어있으면 실패.
        Freshness:
            분기 결산 발표 후 갱신. 연 4 회.
        Dataflow:
            stockCode → Company → calcDcf × 3
            → valueRef × 3 + tableRef.
        TargetMarkets:
            KR (DART) · US (EDGAR). JP (EDINET) 미가용.
    """
    from dartlab.analysis.financial.valuation import calcDcf

    if not stockCode:
        return ToolResult(
            False,
            "stockCode 필수 (6 자리 KR 또는 US ticker).",
            error="missing_stock_code",
        )

    company = resolveCompanyOrNone(stockCode)
    if company is None:
        return ToolResult(
            False,
            f"company_not_resolved: {stockCode}",
            error="company_not_resolved",
        )

    overrides = _dcfOverrides(projectionYears, wacc, terminalGrowthRate)
    if isinstance(overrides, ToolResult):
        return overrides
    try:
        base = calcDcf(company, basePeriod=basePeriod, overrides=overrides, projectionYears=projectionYears)
    except (ArithmeticError, AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return ToolResult(False, f"DCF 평가 실패 ({type(exc).__name__})", error="dcf_all_failed")
    if not base:
        return ToolResult(False, f"평가 자료 부족: {stockCode}", error="series_unavailable")
    basis = base.get("basis") or {}
    waccBase, tgBase = base.get("discountRate"), base.get("terminalGrowth")
    if (
        base.get("enterpriseValue") is None
        or waccBase is None
        or tgBase is None
        or any(
            not math.isclose(v, actual)
            for v, actual in ((wacc, waccBase), (terminalGrowthRate, tgBase))
            if v is not None
        )
    ):
        return ToolResult(
            False,
            base.get("blockedReason") or "요청한 조건으로 평가할 수 없습니다.",
            error="dcf_all_failed",
            data={
                "basis": basis,
                "warnings": base.get("warnings", []),
                "status": "blocked",
                "blockedReason": base.get("blockedReason"),
            },
        )
    requested = ["bear", "base", "bull"] if scenarios is None else scenarios or ["base"]
    if not isinstance(requested, list) or any(name not in ("bear", "base", "bull") for name in requested):
        return ToolResult(False, "시나리오 이름을 확인하세요.", error="invalid_scenarios")
    results, warnings = _evaluateScenarios(company, base, requested, projectionYears)
    return _dcfResponse(stockCode, company, base, results, warnings, overrides, projectionYears)


def _dcfOverrides(projectionYears: int, wacc: float | None, terminalGrowthRate: float | None) -> dict | ToolResult:
    """명시한 퍼센트 값만 검증해 평가 함수에 전달한다."""
    if not isinstance(projectionYears, int) or isinstance(projectionYears, bool) or projectionYears < 1:
        return ToolResult(False, "전망 연수는 양의 정수여야 합니다.", error="invalid_projection_years")
    overrides = {k: v for k, v in (("wacc", wacc), ("terminalGrowth", terminalGrowthRate)) if v is not None}
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in overrides.values()):
        return ToolResult(False, "할인율과 성장률은 유한한 퍼센트 값이어야 합니다.", error="invalid_assumptions")
    if wacc is not None and (wacc <= 0 or (terminalGrowthRate is not None and terminalGrowthRate >= wacc)):
        return ToolResult(False, "할인율은 양수이고 영구성장률보다 커야 합니다.", error="invalid_assumptions")

    return overrides


def _evaluateScenarios(company: Any, base: dict, requested: list[str], projectionYears: int) -> tuple[dict, list[str]]:
    """기준 평가와 같은 전망 기간에 시나리오별 할인율과 성장률을 적용한다."""
    from dartlab.analysis.financial.valuation import calcDcf

    waccBase, tgBase = base["discountRate"], base["terminalGrowth"]
    scenarioDefs = {
        "bear": (waccBase + 1.0, tgBase - 0.5),
        "base": (waccBase, tgBase),
        "bull": (waccBase - 1.0, tgBase + 0.5),
    }
    results: dict[str, dict[str, Any]] = {}
    scenarioWarnings: list[str] = []
    for name, (dr, tg) in scenarioDefs.items():
        if name not in requested:
            continue
        if dr <= 0:
            scenarioWarnings.append(f"[{name}] 할인율이 0 이하이므로 제외")
            continue
        if tg >= dr:
            scenarioWarnings.append(f"[{name}] 영구성장률이 할인율 이상이므로 제외")
            continue
        try:
            result = (
                base
                if name == "base"
                else calcDcf(
                    company,
                    overrides={"wacc": dr, "terminalGrowth": tg},
                    projectionYears=projectionYears,
                )
            )
        except (ArithmeticError, AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
            scenarioWarnings.append(f"[{name}] 평가 실패 ({type(exc).__name__})")
            continue
        if not result or result.get("enterpriseValue") is None:
            scenarioWarnings.append(f"[{name}] {(result or {}).get('blockedReason') or '계산 불가'}")
            continue
        results[name] = _scenarioDict(result, name)
        scenarioWarnings.extend(f"[{name}] {msg}" for msg in result.get("warnings") or [])

    return results, scenarioWarnings


def _dcfResponse(
    stockCode: str,
    company: Any,
    base: dict,
    results: dict,
    scenarioWarnings: list[str],
    overrides: dict,
    projectionYears: int,
) -> ToolResult:
    """동일한 평가 정보에서 표와 시나리오별 원값 참조를 생성한다."""
    basis = base.get("basis") or {}
    sourcePeriod = basis.get("basePeriod")
    waccBase, tgBase = base["discountRate"], base["terminalGrowth"]
    if not results:
        return ToolResult(
            False,
            f"DCF 계산 실패. 모든 시나리오 오류: {stockCode}",
            error="dcf_all_failed",
            data={"warnings": scenarioWarnings},
        )

    # core/confidence.py SSOT — "forecast" = 30 (DCF/예측 가정 기반).
    # "dcf" subtype 라벨은 confidenceMethod 에만 노출, 점수는 forecast 사용.
    confidence = baseScore("forecast")
    corpName = str(getattr(company, "corpName", None) or "")
    unit = base.get("currency") or ("KRW" if detectMarket(stockCode) == "KR" else "USD")

    payload: dict[str, Any] = {
        "stockCode": stockCode,
        "corpName": corpName,
        "currentPrice": base.get("currentPrice"),
        "basis": basis,
        "status": base.get("status"),
        "blockedReason": base.get("blockedReason"),
        "scenarios": results,
        # tableRef의 bounded evidence projection은 rows/rowCount를 보존한다. 시나리오
        # dict만 두면 실제 계산 결과가 저장 경계에서 사라져 빈 표로 오판된다.
        "rows": _scenarioRows(results),
        "rowCount": len(results),
        "assumptions": {
            "waccBase": waccBase,
            "terminalGrowthRateBase": tgBase,
            "projectionYears": projectionYears,
            "shares": basis.get("shares"),
            "sectorLabel": basis.get("sectorLabel"),
            "sectorParamsSource": basis.get("sectorParamsSource"),
            "requested": overrides,
        },
        "warnings": scenarioWarnings,
        "confidence": confidence,
        "confidenceMethod": "dcf",
        "unit": unit,
        "period": sourcePeriod,
        "sourcePeriods": {"valuation": sourcePeriod},
    }

    prefix = _valuationRefPrefix(
        "dcf",
        stockCode,
        bool(overrides) or projectionYears != 5 or len(results) != 3,
        sourcePeriod,
        projectionYears,
        waccBase,
        tgBase,
        results,
    )
    refs: list[Ref] = []
    for name, s in results.items():
        if s.get("perShareValue") is None:
            continue
        refs.append(
            Ref(
                id=f"{prefix}:{name}",
                kind="valueRef",
                title=f"{corpName or stockCode} DCF {name}",
                source="dcfValuation",
                payload={
                    "stockCode": stockCode,
                    "metric": f"intrinsicValue_{name}",
                    "value": s["perShareValue"],
                    "unit": unit,
                    "confidence": confidence,
                    "axis": "valuation",
                    "scenario": name,
                    "period": sourcePeriod,
                    "discountRate": s["discountRate"],
                    "terminalGrowth": s["terminalGrowth"],
                },
            )
        )

    refs.append(
        Ref(
            id=f"{prefix}:matrix",
            kind="tableRef",
            title=f"{corpName or stockCode} DCF 시나리오 매트릭스 ({len(results)} 종)",
            source="dcfValuation",
            payload=payload,
        )
    )
    refs.extend(_dcfPeriodExecutionRefs(stockCode, corpName, sourcePeriod, prefix))

    perBase = results.get("base", {}).get("perShareValue")
    values = [s["perShareValue"] for s in results.values() if s.get("perShareValue") is not None]
    mosBase = results.get("base", {}).get("marginOfSafety")
    parts = [f"{corpName or stockCode} DCF"]
    if perBase is not None:
        parts.append(f"base={perBase:,.0f}")
    if len(values) >= 2:
        parts.append(f"range={min(values):,.0f}~{max(values):,.0f}")
    if mosBase is not None:
        parts.append(f"MoS={mosBase:+.1f}%")

    return ToolResult(True, " · ".join(parts), refs=refs, data=payload)


def _scenarioRows(results: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """DCF 시나리오 결과를 canonical table rows로 안정적으로 투영한다."""
    return [dict(results[name]) for name in ("bear", "base", "bull") if name in results]


def _dcfPeriodExecutionRefs(stockCode: str, corpName: str, period: Any, prefix: str) -> list[Ref]:
    """DCF 산출물의 기준시점과 실행 영수증을 공통 형식으로 만든다."""
    refs: list[Ref] = []
    if period:
        refs.append(
            Ref(
                id=f"{prefix}:date:{period}",
                kind="dateRef",
                title=f"{corpName or stockCode} DCF 기준시점",
                source=f"{prefix}:matrix",
                payload={"stockCode": stockCode, "period": period},
            )
        )
    refs.append(
        Ref(
            id=f"{prefix}:execution",
            kind="executionRef",
            title=f"{corpName or stockCode} DCF 실행 영수증",
            source="dcfValuation",
            payload={"stockCode": stockCode, "period": period, "status": "complete"},
        )
    )
    return refs


__all__ = ["dcfValuationTool"]
