"""거시 시나리오 주당 가치 분포 엔진.

5개 매크로 시나리오 × pro-forma 기업 잉여현금흐름(FCFF) → DCF → Monte Carlo 분포.
기업가치에서 dcf 와 같은 순차입금과 비지배지분을 차감한다. 잉여현금흐름이나 순차입금으로 가치를
계산할 수 없는 회사는 값을 비우고 이유를 제공한다.
적정가가 아니라 거시 충격에 주당 가치가 흔들리는 폭을 보인다. 적정가 숫자는 dFV 하나다.
매출 성장률은 최근 3년 성장률(dFV 2단계 DCF와 같은 상한·하한)에서 시작해
마지막 해에 장기 명목 성장률(기준 시나리오 실질 GDP 성장률 + CPI)로 수렴한다.

외부 의존성 제로 (random, math 모듈만 사용).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from dartlab.analysis.financial.proforma import (
    buildProforma,
    computeCompanyWacc,
    extractHistoricalRatios,
)
from dartlab.analysis.forecast.prediction import adjustProbabilities
from dartlab.analysis.valuation._dcfInputs import _discountFcff, _fcfIssue
from dartlab.analysis.valuation.dcf import _equityBasis, _equityValues
from dartlab.analysis.valuation.types import HIGH_GROWTH_CAP, HIGH_GROWTH_FLOOR, clampHighGrowth
from dartlab.core.utils.extract import getTTM
from dartlab.synth.scenario import (
    PRESET_SCENARIOS,
    MacroScenario,
    SectorElasticity,
    getElasticity,
    getNoiseSigma,
)

if TYPE_CHECKING:
    from dartlab.analysis.financial.proforma import ProFormaResult
    from dartlab.analysis.forecast.prediction import ContextSignals


# ══════════════════════════════════════
# Cholesky 분해 (순수 Python -- numpy 의존 없음)
# ══════════════════════════════════════


def _choleskyDecompose(matrix: list[list[float]]) -> list[list[float]]:
    """상관행렬 → 하삼각 행렬 L (L × L^T = matrix)."""
    n = len(matrix)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                val = matrix[i][i] - s
                L[i][j] = math.sqrt(max(val, 0.0))
            else:
                L[i][j] = (matrix[i][j] - s) / L[j][j] if L[j][j] > 0 else 0.0
    return L


def _choleskyMultiply(L: list[list[float]], z: list[float]) -> list[float]:
    """L × z = 상관된 난수 벡터."""
    n = len(z)
    result = [0.0] * n
    for i in range(n):
        result[i] = sum(L[i][j] * z[j] for j in range(i + 1))
    return result


# ══════════════════════════════════════
# 데이터 구조
# ══════════════════════════════════════


@dataclass
class ScenarioPriceTarget:
    """단일 시나리오의 주당 가치."""

    scenarioName: str
    probability: float
    proforma: ProFormaResult
    enterprise_value: float | None
    equity_value: float | None
    per_share_value: float | None
    wacc_used: float
    terminalGrowth: float
    implied_per: float | None
    blockedReason: str | None = None


@dataclass
class PriceTargetResult:
    """거시 시나리오 주당 가치 분포 전체 결과. weighted_target 은 시나리오 가중값이고 적정가가 아니다."""

    scenarios: list[ScenarioPriceTarget]
    weighted_target: float | None
    percentiles: dict[str, float]  # p10, p25, p50, p75, p90
    expected_value: float | None
    currentPrice: float | None
    upsidePct: float | None
    probability_above_current: float | None
    signal: str | None  # strong_buy / buy / hold / sell / strong_sell
    confidence: str  # high / medium / low
    wacc_details: dict[str, float]
    warnings: list[str] = field(default_factory=list)
    status: str = "usable"
    blockedReason: str | None = None

    DISCLAIMER: str = "본 분석은 투자 참고용이며 투자 권유가 아닙니다."

    def __repr__(self) -> str:
        lines = ["[거시 시나리오 주당 가치 분포]"]
        if self.weighted_target is not None:
            lines.append(f"  시나리오 가중값: {self.weighted_target:,.0f}원")
        else:
            lines.append("  시나리오 가중값: 미산출")
        if self.currentPrice:
            lines.append(f"  현재가: {self.currentPrice:,.0f}원")
            if self.upsidePct is not None:
                lines.append(f"  업사이드: {self.upsidePct:+.1f}%")
            if self.probability_above_current is not None:
                lines.append(f"  현재가 상회 확률: {self.probability_above_current:.0f}%")
        lines.append(f"  신뢰도: {self.confidence}")
        lines.append("")

        # 시나리오별
        lines.append("  === 시나리오별 주당 가치 ===")
        lines.append("  시나리오         | 확률  | 주당 가치     | EV")
        lines.append("  -----------------|-------|--------------|----------")
        for s in self.scenarios:
            value = f"{s.per_share_value:>12,.0f}원" if s.per_share_value is not None else f"{'미산출':>12s}"
            ev = f"{s.enterprise_value / 1e8:>8,.0f}억" if s.enterprise_value is not None else "미산출"
            lines.append(f"  {s.scenarioName:<16s} | {s.probability * 100:4.0f}% | {value} | {ev}")

        # 분포
        lines.append("")
        lines.append("  === Monte Carlo 분포 ===")
        for k, v in sorted(self.percentiles.items()):
            lines.append(f"  {k}: {v:,.0f}원")

        if self.warnings:
            lines.append("")
            for w in self.warnings:
                lines.append(f"  ⚠ {w}")
        lines.append(f"\n  ※ {self.DISCLAIMER}")
        return "\n".join(lines)


# ══════════════════════════════════════
# 시나리오 확률 가중치
# ══════════════════════════════════════

SCENARIO_PROBABILITIES: dict[str, float] = {
    "baseline": 0.40,
    "rate_hike": 0.20,
    "china_slowdown": 0.15,
    "semiconductor_down": 0.15,
    "adverse": 0.10,
}


# ══════════════════════════════════════
# 핵심 함수
# ══════════════════════════════════════


def _longRunNominalGrowth() -> float:
    """장기 성장률(%) = 기준 시나리오 마지막 해의 실질 GDP 성장률 + CPI."""
    baseline = PRESET_SCENARIOS["baseline"]
    return baseline.gdpGrowth[-1] + baseline.cpi[-1]


def _convergedGrowthPath(baseGrowth: float, longRunGrowth: float, years: int = 5) -> list[float]:
    """1년차 baseGrowth에서 마지막 해 longRunGrowth까지 선형으로 수렴하는 성장률 경로.

    최근 3년 성장률을 5년 내내 유지하면 고성장 회사의 매출이 몇 배로 부풀어 주당 가치가 과대해진다.
    """
    if years <= 1:
        return [baseGrowth]
    step = (longRunGrowth - baseGrowth) / (years - 1)
    return [baseGrowth + step * i for i in range(years)]


def _deriveRevenuePathFromMacro(
    baseGrowth: float,
    scenario: MacroScenario,
    elasticity: SectorElasticity,
    years: int = 5,
    longRunGrowth: float | None = None,
) -> list[float]:
    """매크로 시나리오 + 섹터 감응도 → 5년 매출 성장률 경로.

    기준 경로는 1년차 baseGrowth(최근 3년 성장률)에서 5년차 장기 성장률(명목 GDP 수준)로 선형 수렴한다.
    여기에 baseline GDP 대비 시나리오 GDP 차이 x β와 환율 효과를 더하고, 이 거시 충격은 3년차부터 줄어든다.
    """
    if longRunGrowth is None:
        longRunGrowth = _longRunNominalGrowth()
    anchor = _convergedGrowthPath(baseGrowth, longRunGrowth, years)
    baseline_gdp = PRESET_SCENARIOS["baseline"].gdpGrowth
    path = []
    for i in range(years):
        gdp_idx = min(i, len(scenario.gdpGrowth) - 1)
        base_gdp_idx = min(i, len(baseline_gdp) - 1)

        gdp_delta = scenario.gdpGrowth[gdp_idx] - baseline_gdp[base_gdp_idx]
        fx_delta = 0.0
        if i < len(scenario.krwUsd) and scenario.krwUsd[0] > 0:
            fx_pct = (scenario.krwUsd[min(i, len(scenario.krwUsd) - 1)] / scenario.krwUsd[0] - 1) * 100
            fx_delta = fx_pct / 10 * elasticity.revenueToFx  # 환율 10% 변화당

        shock = gdp_delta * elasticity.revenueToGdp + fx_delta
        # 거시 충격은 3년차부터 0.7배, 5년차에 0.35배로 줄어든다(기존 평균 회귀와 같은 비율).
        if i >= 2:
            shock *= 0.7
        if i >= 4:
            shock *= 0.5

        path.append(round(anchor[i] + shock, 2))
    return path


def _dcfFromProforma(
    proforma: ProFormaResult, wacc: float, basis: dict, terminalGrowth: float = 2.0
) -> tuple[float | None, float | None, float | None, str | None]:
    """추정재무제표의 기업 잉여현금흐름을 할인하고 dcf 와 같은 순차입금·비지배지분을 차감한다.

    Returns:
        (기업가치, 지배주주 지분가치, 주당 가치, 계산하지 못한 이유). 지분가치가 음수이면 주주의 유한책임에
        따라 주당 가치는 0이다.
    """
    ev, _, reason = _discountFcff([p.fcff for p in proforma.projections], wacc, terminalGrowth)
    if ev is None:
        return None, None, None, reason
    equity, perShare, _, reason = _equityValues(ev, basis, None)
    return ev, equity, max(perShare, 0.0) if perShare is not None else None, reason


def _monteCarloPriceDistribution(
    series: dict,
    baseGrowth: float,
    elasticity: SectorElasticity,
    wacc: float,
    terminalGrowth: float,
    basis: dict,
    iterations: int = 5000,
    seed: int | None = None,
    sizeClass: str = "Mid",
    longRunGrowth: float | None = None,
) -> tuple[dict[str, float], float | None, list[float]]:
    """v2 Multi-Noise MC — 5변수 동시 noise + NWC + sizeClass σ.

    5개 변수: growth, margin, wacc, capex, tax
    sizeClass별 σ 차등: Small 1.5x, Mid 1.0x, Large 0.8x
    성장률은 시나리오 경로와 같이 baseGrowth에서 5년차 장기 성장률로 수렴하는 경로에 noise를 더한다.

    Returns:
        (percentiles, probability_above_current, all_values)
    """
    revenue = getTTM(series, "IS", "sales") or 0
    if basis["shares"] is None or basis["netDebt"] is None or revenue <= 0:
        return {}, None, []

    # 로컬 RNG 인스턴스 — 전역 random 상태 미오염 (동일 seed → 동일 시퀀스, 동작 무변경).
    rng = random.Random(seed)
    ratios = extractHistoricalRatios(series)
    values: list[float] = []
    if longRunGrowth is None:
        longRunGrowth = _longRunNominalGrowth()
    growthAnchor = _convergedGrowthPath(baseGrowth, longRunGrowth, 5)

    # v3: sizeClass별 sigma + Cholesky 상관
    sigma_growth = getNoiseSigma("growth", sizeClass)
    sigma_margin = getNoiseSigma("margin", sizeClass)
    sigma_wacc = getNoiseSigma("wacc", sizeClass)
    sigma_capex = getNoiseSigma("capex", sizeClass)
    sigma_tax = getNoiseSigma("tax", sizeClass)
    sigmas = [sigma_growth, sigma_margin, sigma_wacc, sigma_capex, sigma_tax]

    # 상관행렬: growth-margin 동조, wacc-growth 역상관
    # [growth, margin, wacc, capex, tax]
    corr = [
        [1.0, 0.4, -0.3, 0.2, 0.0],  # growth
        [0.4, 1.0, -0.2, 0.0, 0.0],  # margin (경기 좋으면 마진도 개선)
        [-0.3, -0.2, 1.0, 0.0, 0.1],  # wacc (금리 상승 시 성장 둔화)
        [0.2, 0.0, 0.0, 1.0, 0.0],  # capex
        [0.0, 0.0, 0.1, 0.0, 1.0],  # tax
    ]
    chol = _choleskyDecompose(corr)
    margins = [
        ratios.yearValue("gross_margin", i)
        - ratios.yearValue("sga_ratio", i)
        - (0.0 if ratios.dep_in_sga else ratios.yearValue("depreciation_ratio", i))
        for i in range(5)
    ]

    for _ in range(iterations):
        # v3: Cholesky 기반 상관 noise
        z = [rng.gauss(0, 1) for _ in range(5)]
        correlated = _choleskyMultiply(chol, z)
        growth_noise = correlated[0] * sigmas[0]
        margin_noise = correlated[1] * sigmas[1]
        wacc_noise = correlated[2] * sigmas[2]
        capex_noise = correlated[3] * sigmas[3]
        tax_noise = correlated[4] * sigmas[4]

        noisyRatios = replace(
            ratios,
            capex_to_revenue=max(0.0, ratios.capex_to_revenue + capex_noise),
            effective_tax_rate=max(0.0, min(ratios.effective_tax_rate + tax_noise, 50.0)),
        )
        noisyWacc = max(terminalGrowth + 1.0, min(wacc + wacc_noise, 25.0))

        rev = revenue
        nwc = ratios.workingCapital(rev)
        flows: list[float] = []
        for i in range(5):
            rev *= 1 + (growthAnchor[i] + growth_noise) / 100
            fcff, nwc = noisyRatios.freeCashFlow(rev, rev * (margins[i] + margin_noise) / 100, nwc, i)
            flows.append(fcff)

        ev, _, _ = _discountFcff(flows, noisyWacc, terminalGrowth)
        equity = ev - basis["netDebt"] - basis["nci"] if ev is not None else 0.0
        values.append(max(equity / basis["shares"], 0.0))

    if not values:
        return {}, None, []

    values.sort()
    n = len(values)

    def pct(p: float) -> float:
        """백분위 값 추출.

        Capabilities:
            - 정렬된 values 리스트에서 p 백분위 인덱스 추출

        Parameters
        ----------
        p : float
            백분위 (0.0~1.0).

        Returns
        -------
        float
            해당 백분위의 값.

        Example:
            >>> pct(0.5)  # 중앙값
            12345.0

        Requires:
            상위 스코프 values (정렬됨) + n 변수.

        Raises:
            없음 — 인덱스는 n-1 로 clamp.
        """
        idx = int(n * p)
        return values[min(idx, n - 1)]

    percentiles = {
        "p10": pct(0.10),
        "p25": pct(0.25),
        "p50": pct(0.50),
        "p75": pct(0.75),
        "p90": pct(0.90),
    }

    return percentiles, None, values


def _classifySignal(
    upsidePct: float | None,
    percentiles: dict[str, float],
    currentPrice: float | None,
) -> str:
    """upside와 분포로 투자 신호 판정."""
    if upsidePct is None:
        return "hold"

    p10 = percentiles.get("p10", 0)
    p90 = percentiles.get("p90", float("inf"))

    if upsidePct > 30 and currentPrice and p10 > currentPrice:
        return "strong_buy"
    if upsidePct > 15:
        return "buy"
    if upsidePct < -30 and currentPrice and p90 < currentPrice:
        return "strong_sell"
    if upsidePct < -15:
        return "sell"
    return "hold"


def _sectorProbabilities(sectorKey, probs) -> dict[str, float]:
    probs = dict(probs)
    # 반도체 아닌 업종은 semiconductor_down 확률을 baseline에 재배분
    if sectorKey and sectorKey != "반도체" and "semiconductor_down" in probs:
        semi_prob = probs.pop("semiconductor_down")
        probs["baseline"] = probs.get("baseline", 0.4) + semi_prob

    # 확률 정규화
    total_prob = sum(probs.values())
    if total_prob > 0 and abs(total_prob - 1.0) > 0.001:
        probs = {k: v / total_prob for k, v in probs.items()}
    return probs


def _projectScenarioTargets(
    probs, baseGrowth, elasticity, longRunGrowth, pfSeries, marketCap, wacc, terminalGrowth, basis, issue, warnings
) -> list[ScenarioPriceTarget]:
    """시나리오별 추정재무제표와 주당 가치. issue 가 있으면 추정재무제표만 만들고 가치는 비운다."""
    scenario_targets: list[ScenarioPriceTarget] = []
    for name, prob in probs.items():
        scenario = PRESET_SCENARIOS.get(name)
        if not scenario:
            warnings.append(f"미지원 시나리오: {name}")
            continue

        rev_path = _deriveRevenuePathFromMacro(baseGrowth, scenario, elasticity, longRunGrowth=longRunGrowth)
        pf = buildProforma(
            pfSeries,
            revenueGrowthPath=rev_path,
            sectorElasticity=elasticity,
            marketCap=marketCap,
            scenarioName=scenario.label,
        )
        ev, eq, per_share, reason = None, None, None, issue
        if issue is None:
            ev, eq, per_share, reason = _dcfFromProforma(pf, wacc, basis, terminalGrowth)

        # Implied P/E
        last_ni = pf.projections[-1].net_income if pf.projections else 0
        implied_per = eq / last_ni if eq is not None and last_ni and last_ni > 0 else None

        scenario_targets.append(
            ScenarioPriceTarget(
                scenarioName=name,
                probability=prob,
                proforma=pf,
                enterprise_value=ev,
                equity_value=eq,
                per_share_value=per_share,
                wacc_used=wacc,
                terminalGrowth=terminalGrowth,
                implied_per=implied_per,
                blockedReason=reason,
            )
        )
    return scenario_targets


def _weightedTarget(targets: list[ScenarioPriceTarget], issue: str | None) -> tuple[float | None, str | None]:
    """시나리오 가중값과 계산하지 못한 이유. 계산하지 못한 시나리오가 있으면 나머지만으로 가중하지 않는다."""
    if issue or not targets:
        return None, issue or "계산한 거시 시나리오가 없습니다."
    for target in targets:
        if target.per_share_value is None:
            return None, f"{target.proforma.scenarioName} 시나리오: {target.blockedReason}"
    if any(t.scenarioName == "baseline" and not t.per_share_value for t in targets):
        return None, "기준 시나리오의 기업가치가 순차입금과 비지배지분보다 작아 주당 가치를 계산할 수 없습니다."
    return sum((t.per_share_value or 0.0) * t.probability for t in targets), None


def computePriceTarget(
    series: dict,
    sectorKey: str | None = None,
    currentPrice: float | None = None,
    shares: int | None = None,
    marketCap: float | None = None,
    terminalGrowth: float = 2.0,
    mcIterations: int = 5000,
    mcSeed: int | None = None,
    scenarioProbabilities: dict[str, float] | None = None,
    contextSignals: ContextSignals | None = None,
    quarterlySeries: dict | None = None,
    wacc: float | None = None,
    waccDetails: dict | None = None,
) -> PriceTargetResult:
    """메인 — 5시나리오 × pro-forma → DCF → Monte Carlo → 확률 분포 → signal.

    v2: context_signals가 있으면 확률 동적 재가중 + sizeClass별 MC σ 차등.

    Capabilities:
        - 5 시나리오 (baseline/optimistic/pessimistic/...) pro-forma DCF 가중평균
        - Monte Carlo 5000회 σ 시뮬레이션 → 백분위 분포 (p10~p90)
        - context_signals 기반 확률 동적 재가중 + sizeClass 별 σ 차등

    Parameters
    ----------
    series : dict
        시계열 dict (unwrap 완료).
    sectorKey : str, optional
        업종 키 (SectorElasticity 조회).
    currentPrice : float, optional
        현재 주가 (원).
    shares : int, optional
        발행주식수.
    marketCap : float, optional
        시가총액 (WACC의 equity weight 계산용) (원).
    terminalGrowth : float
        영구성장률 (%).
    mcIterations : int
        Monte Carlo 반복 횟수.
    mcSeed : int, optional
        난수 시드 (재현용).
    scenarioProbabilities : dict[str, float], optional
        시나리오별 확률 오버라이드.
    contextSignals : ContextSignals, optional
        v2 맥락 신호 (확률 재가중 + MC σ 차등).
    quarterlySeries : dict, optional
        분기 시계열. pro-forma, 과거 비율, Monte Carlo 는 분기 시계열을 4분기씩 묶어 읽는다.
        series 가 연간 시계열이면 반드시 넘긴다. 없으면 series 를 쓴다.
    wacc : float, optional
        회사 할인율 정본 값 (%). 없으면 업종 탄력성 베타로 계산한다.
    waccDetails : dict, optional
        wacc 의 구성 요소. wacc 와 함께 넘긴다.

    Returns
    -------
    PriceTargetResult
        weighted_target : float. 시나리오 확률 가중 주당 가치(원). 적정가가 아니다
        upsidePct : float — 현재가 대비 upside (%)
        signal : str. 제거 예정(0.15.0). 상승여력 구간 라벨이며 upsidePct, percentiles 를 쓴다.
        scenarios : dict — 시나리오별 DCF 결과
        percentiles : dict — Monte Carlo 백분위 분포

    Example:
        >>> r = computePriceTarget(series, sectorKey="반도체", currentPrice=75000,
        ...                         shares=5e9, marketCap=4.5e14)
        >>> r.target, r.signal

    Guide:
        v2 context_signals 미지정 시 default sizeClass="Mid" + 정적 확률.
        반도체 외 업종은 semiconductor_down 확률을 baseline 으로 재배분.

    When:
        거시 충격(경기 하강, 금리 상승 등)에 주당 가치가 얼마나 흔들리는지 볼 때.

    How:
        computePriceTarget(series, sectorKey="반도체", currentPrice=p, shares=s, ...).

    Requires:
        SectorElasticity + PRESET_SCENARIOS + buildProforma + computeCompanyWacc +
        getRevenueGrowth3Y.

    Raises:
        없음 — 결측은 warnings 누적.

    See Also:
        - Analyst.report : 본 결과를 dcf 채널로 흡수
        - calcDFV : 보다 종합적인 dFV 진입점

    AIContext:
        적정가로 인용하지 않는다. 적정가는 dFV 를 인용하고, 이 결과는 p10/p90 을 거시 충격 폭으로만 인용한다.
    """
    warnings: list[str] = []
    basis = _equityBasis(series, shares)
    issue = _fcfIssue(series) or _equityValues(0.0, basis, None)[3]
    probs = scenarioProbabilities or dict(SCENARIO_PROBABILITIES)
    elasticity = getElasticity(sectorKey)

    # v2: context_signals가 있으면 확률 재가중
    sizeClass = "Mid"
    if contextSignals:
        sizeClass = contextSignals.sizeClass
        probs = adjustProbabilities(probs, contextSignals)
        if contextSignals.reasoning:
            warnings.append(f"맥락 기반 확률 재가중 ({len(contextSignals.reasoning)}개 규칙 적용)")

    # pro-forma 와 과거 비율은 분기 시계열을 4분기씩 묶는다. 연간 시계열을 넣으면 4년을
    # 한 해로 묶어 기준 실적이 몇 배로 부풀었다.
    pfSeries = quarterlySeries if quarterlySeries is not None else series

    # WACC. 회사 할인율 정본을 받으면 그 값을 쓰고, 없을 때만 업종 탄력성 베타로 계산한다.
    if wacc is not None:
        wacc_details = dict(waccDetails or {})
    else:
        wacc, wacc_details = computeCompanyWacc(
            series,
            sectorElasticity=elasticity,
            marketCap=marketCap,
        )

    # 기준 매출 성장률 (3년 CAGR)
    from dartlab.core.utils.extract import getRevenueGrowth3Y

    baseGrowth = getRevenueGrowth3Y(series)
    if baseGrowth is None:
        baseGrowth = 3.0
        warnings.append("매출 성장률 데이터 부족 — 기본값 3% 사용")

    # 1년차 성장률은 dFV 2단계 DCF 와 같은 범위로 제한한다. 기준 매출이 최근 4분기 합계라 이미 반영된
    # 고성장을 3년 성장률로 한 번 더 곱하면 저점에서 반등한 회사의 매출이 몇 배로 부풀었다.
    clampedGrowth = clampHighGrowth(baseGrowth)
    if clampedGrowth != baseGrowth:
        warnings.append(
            f"최근 3년 매출 성장률 {baseGrowth:.1f}%를 1년차 성장률 범위({HIGH_GROWTH_FLOOR:.0f}%~"
            f"{HIGH_GROWTH_CAP:.0f}%)로 제한해 {clampedGrowth:.1f}%에서 시작합니다."
        )
        baseGrowth = clampedGrowth
    longRunGrowth = _longRunNominalGrowth()

    probs = _sectorProbabilities(sectorKey, probs)

    scenario_targets = _projectScenarioTargets(
        probs,
        baseGrowth,
        elasticity,
        longRunGrowth,
        pfSeries,
        marketCap,
        wacc,
        terminalGrowth,
        basis,
        issue,
        warnings,
    )

    weighted_target, blocked_reason = _weightedTarget(scenario_targets, issue)
    if blocked_reason:
        warnings.append(blocked_reason)

    percentiles: dict[str, float] = {}
    mc_values: list[float] = []
    if weighted_target is not None:
        percentiles, _, mc_values = _monteCarloPriceDistribution(
            pfSeries,
            baseGrowth,
            elasticity,
            wacc,
            terminalGrowth,
            basis,
            mcIterations,
            mcSeed,
            sizeClass=sizeClass,
            longRunGrowth=longRunGrowth,
        )

    # upside
    upsidePct: float | None = None
    prob_above: float | None = None
    if weighted_target is not None and currentPrice and currentPrice > 0:
        upsidePct = (weighted_target / currentPrice - 1) * 100
        if mc_values:
            above_count = sum(1 for v in mc_values if v > currentPrice)
            prob_above = above_count / len(mc_values) * 100

    # expected value (MC 평균)
    expected_value = sum(mc_values) / len(mc_values) if mc_values else weighted_target

    # signal
    signal = _classifySignal(upsidePct, percentiles, currentPrice) if weighted_target is not None else None

    # 신뢰도
    ratios = extractHistoricalRatios(pfSeries)
    confidence = ratios.confidence if weighted_target is not None else "unavailable"
    warnings.extend(w for w in ratios.warnings if w not in warnings)

    return PriceTargetResult(
        scenarios=scenario_targets,
        weighted_target=weighted_target,
        percentiles=percentiles,
        expected_value=expected_value,
        currentPrice=currentPrice,
        upsidePct=upsidePct,
        probability_above_current=prob_above,
        signal=signal,
        confidence=confidence,
        wacc_details=wacc_details,
        warnings=warnings,
        status="usable" if weighted_target is not None else "blocked",
        blockedReason=blocked_reason,
    )
