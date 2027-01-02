"""3-Statement Pro-Forma 재무제표 엔진.

과거 재무제표에서 구조적 비율을 추출하고,
매출 성장 경로에 따라 IS → BS → CF 연결 모델을 생성한다.

외부 의존성 제로 (math 모듈만 사용).
"""

from __future__ import annotations

import functools
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from dartlab.core.utils.extract import (
    getLatest,
    getTTM,
)

if TYPE_CHECKING:
    from dartlab.synth.scenario import SectorElasticity

# ══════════════════════════════════════
# 데이터 구조
# ══════════════════════════════════════


@dataclass
class HistoricalRatios:
    """과거 재무제표에서 추출한 구조적 비율 — pro-forma의 입력."""

    gross_margin: float  # 매출총이익률 (%)
    sga_ratio: float  # 판관비/매출 (%)
    effective_tax_rate: float  # 유효세율 (%)
    depreciation_ratio: float  # 감가상각/매출 (%)
    interest_rate_on_debt: float  # 이자비용/평균차입금 (%)
    nwc_to_revenue: float  # 순운전자본/매출 (%)
    capex_to_revenue: float  # CAPEX/매출 (%) — 양수 저장
    dividend_payout: float  # 배당성향 (%)
    receivables_to_revenue: float  # 매출채권/매출 (%)
    inventory_to_revenue: float  # 재고/매출 (%)
    payables_to_revenue: float  # 매입채무/매출 (%)
    years_used: int
    confidence: str  # "high" | "medium" | "low"
    dep_in_sga: bool = False  # v3: D&A가 SGA에 포함된 IS 구조 (이중 차감 방지)
    warnings: list[str] = field(default_factory=list)
    trends: dict[str, float] = field(default_factory=dict)  # 비율별 연간 트렌드 (v2)
    ranges: dict[str, tuple[float, float]] = field(default_factory=dict)
    missingInputs: list[str] = field(default_factory=list)
    # v4: 영업레버리지 (고정+변동비 분해, 06 D5). 원가·판관비를 매출에 회귀:
    # cost = fixed(원) + var_ratio*revenue. reliable=False 면 순변동비(현행)로 폴백.
    cogs_fixed: float = 0.0
    cogs_var_ratio: float = 0.0
    sga_fixed: float = 0.0
    sga_var_ratio: float = 0.0
    oplev_reliable: bool = False

    def yearValue(self, key: str, yearIndex: int) -> float:
        """전망 연도의 비율(%). 추세는 관측한 연간 값의 범위 안에서만 연장한다.

        Args:
            key: 비율 필드 이름.
            yearIndex: 전망 첫해를 0으로 하는 연도 번호.

        Returns:
            비율(%).

        Raises:
            AttributeError: 없는 비율 이름을 지정한 경우.

        Example:
            >>> ratios.yearValue("gross_margin", 0)  # doctest: +SKIP
            30.0
        """
        base = getattr(self, key)
        low, high = self.ranges.get(key, (base, base))
        value = base + self.trends.get(key, 0.0) * yearIndex
        return max(min(low, base), min(value, max(high, base)))

    def freeCashFlow(
        self, revenue: float, operatingIncome: float, previousNwc: float, yearIndex: int = 0
    ) -> tuple[float, float]:
        """영업이익에서 세금, 순투자, 운전자본 증가를 차감한 기업 잉여현금흐름과 그해 운전자본.

        감가상각비는 설비투자까지만 더한다. 사용권자산 상각처럼 설비투자를 초과하는 상각을 계속 더하면
        자산을 교체하지 않고 매출을 유지하는 전망이 된다.

        Args:
            revenue: 그해 매출.
            operatingIncome: 그해 영업이익.
            previousNwc: 직전 연도 순운전자본.
            yearIndex: 전망 첫해를 0으로 하는 연도 번호.

        Returns:
            (기업 잉여현금흐름, 순운전자본).

        Raises:
            없음.

        Example:
            >>> ratios.freeCashFlow(1000.0, 100.0, 50.0)  # doctest: +SKIP
            (60.0, 55.0)
        """
        nwc = self.workingCapital(revenue)
        netInvestmentRatio = self.yearValue("capex_to_revenue", yearIndex) - self.yearValue(
            "depreciation_ratio", yearIndex
        )
        tax = max(operatingIncome, 0.0) * self.effective_tax_rate / 100
        netInvestment = revenue * max(netInvestmentRatio, 0.0) / 100
        return operatingIncome - tax - netInvestment - (nwc - previousNwc), nwc

    def workingCapital(self, revenue: float) -> float:
        """매출에 비례하는 매출채권 + 재고자산 - 매입채무.

        Args:
            revenue: 매출.

        Returns:
            순운전자본.

        Raises:
            없음.

        Example:
            >>> ratios.workingCapital(1000.0)  # doctest: +SKIP
            170.0
        """
        return revenue * (self.receivables_to_revenue + self.inventory_to_revenue - self.payables_to_revenue) / 100

    def __repr__(self) -> str:
        lines = [f"[과거 비율 분석 ({self.years_used}년, 신뢰도: {self.confidence})]"]
        lines.append(f"  매출총이익률: {self.gross_margin:.1f}%")
        lines.append(f"  판관비율: {self.sga_ratio:.1f}%{'  (D&A 포함)' if self.dep_in_sga else ''}")
        lines.append(f"  유효세율: {self.effective_tax_rate:.1f}%")
        lines.append(f"  감가상각/매출: {self.depreciation_ratio:.1f}%{'  (EBITDA 전용)' if self.dep_in_sga else ''}")
        lines.append(f"  CAPEX/매출: {self.capex_to_revenue:.1f}%")
        lines.append(f"  차입 이자율: {self.interest_rate_on_debt:.1f}%")
        lines.append(f"  NWC/매출: {self.nwc_to_revenue:.1f}%")
        lines.append(f"  배당성향: {self.dividend_payout:.1f}%")
        if self.trends:
            lines.append(
                f"  트렌드: {', '.join(f'{k}={v:+.2f}%p/yr' for k, v in self.trends.items() if abs(v) > 0.01)}"
            )
        if self.warnings:
            for w in self.warnings:
                lines.append(f"  ⚠ {w}")
        return "\n".join(lines)


@dataclass
class ProFormaYear:
    """단일 연도 pro-forma — IS + BS + CF 전체."""

    year_offset: int  # +1, +2, ... +5

    # IS
    revenue: float = 0
    cogs: float = 0
    gross_profit: float = 0
    sga: float = 0
    depreciation: float = 0
    operating_income: float = 0
    interest_expense: float = 0
    ebt: float = 0
    tax: float = 0
    net_income: float = 0
    ebitda: float = 0

    # BS
    cash: float = 0
    receivables: float = 0
    inventories: float = 0
    other_current_assets: float = 0
    current_assets: float = 0
    ppe_net: float = 0
    other_noncurrent_assets: float = 0
    total_assets: float = 0
    payables: float = 0
    short_term_debt: float = 0
    other_current_liabilities: float = 0
    current_liabilities: float = 0
    long_term_debt: float = 0
    other_noncurrent_liabilities: float = 0
    total_liabilities: float = 0
    retained_earnings: float = 0
    total_equity: float = 0

    # CF
    ocf: float = 0
    capex: float = 0
    fcf: float = 0
    dividends: float = 0
    financing_cf: float = 0
    net_cash_change: float = 0

    # 검증
    bs_balanced: bool = True
    operating_tax: float = 0
    delta_nwc: float = 0
    fcff: float = 0


@dataclass
class ProFormaResult:
    """3-statement pro-forma 전체 결과."""

    historical_ratios: HistoricalRatios
    base_year: dict[str, float | None]
    projections: list[ProFormaYear]
    scenarioName: str
    revenueGrowthPath: list[float]
    wacc: float
    wacc_details: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    DISCLAIMER: str = "본 분석은 투자 참고용이며 투자 권유가 아닙니다."

    def __repr__(self) -> str:
        lines = [f"[Pro-Forma 재무제표 — {self.scenarioName}]"]
        lines.append(f"  WACC: {self.wacc:.1f}%")
        lines.append(f"  성장률: {' → '.join(f'{g:+.1f}%' for g in self.revenueGrowthPath)}")
        lines.append("")

        # IS 요약
        lines.append("  === 손익계산서 (IS) ===")
        lines.append("  연도   |    매출    |  영업이익  |  순이익   | EBITDA")
        lines.append("  -------|-----------|-----------|----------|----------")
        for p in self.projections:
            lines.append(
                f"  +{p.year_offset}년  | {p.revenue / 1e8:>9,.0f}억 | {p.operating_income / 1e8:>9,.0f}억 "
                f"| {p.net_income / 1e8:>8,.0f}억 | {p.ebitda / 1e8:>8,.0f}억"
            )

        # BS 요약
        lines.append("")
        lines.append("  === 재무상태표 (BS) ===")
        lines.append("  연도   |   총자산   |  총부채   |  총자본   |  현금")
        lines.append("  -------|-----------|----------|----------|----------")
        for p in self.projections:
            bal = "✓" if p.bs_balanced else "✗"
            lines.append(
                f"  +{p.year_offset}년  | {p.total_assets / 1e8:>9,.0f}억 | {p.total_liabilities / 1e8:>8,.0f}억 "
                f"| {p.total_equity / 1e8:>8,.0f}억 | {p.cash / 1e8:>8,.0f}억 {bal}"
            )

        # CF 요약
        lines.append("")
        lines.append("  === 현금흐름표 (CF) ===")
        lines.append("  연도   |    OCF    |   CAPEX   |   FCF    |  배당")
        lines.append("  -------|-----------|-----------|----------|----------")
        for p in self.projections:
            lines.append(
                f"  +{p.year_offset}년  | {p.ocf / 1e8:>9,.0f}억 | {p.capex / 1e8:>9,.0f}억 "
                f"| {p.fcf / 1e8:>8,.0f}억 | {p.dividends / 1e8:>8,.0f}억"
            )

        if self.warnings:
            lines.append("")
            for w in self.warnings:
                lines.append(f"  ⚠ {w}")
        lines.append(f"\n  ※ {self.DISCLAIMER}")
        return "\n".join(lines)


# ══════════════════════════════════════
# 유틸
# ══════════════════════════════════════


def _median(values: list[float]) -> float:
    """순수 Python 중위값."""
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    if n % 2 == 1:
        return s[n // 2]
    return (s[n // 2 - 1] + s[n // 2]) / 2


def _removeOutliersIqr(values: list[float]) -> list[float]:
    """IQR 기반 이상치 제거 (Q1 - 1.5×IQR ~ Q3 + 1.5×IQR)."""
    if len(values) < 4:
        return values
    s = sorted(values)
    n = len(s)
    q1 = s[n // 4]
    q3 = s[3 * n // 4]
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    return [v for v in values if lower <= v <= upper]


def _weightedRatio(values: list[float]) -> tuple[float, float]:
    """최근 가중 비율 + 연간 트렌드 기울기.

    v2 Adaptive Ratio: 정적 중위값 대신 최근 데이터에 높은 가중치를 두고,
    방향성(트렌드)도 함께 추출한다.

    Returns:
        (weighted_value, trend_per_year)
    """
    if not values:
        return 0.0, 0.0
    if len(values) == 1:
        return values[0], 0.0

    # IQR 이상치 제거 — 원본 순서 유지를 위해 인덱스 기반
    cleaned = _removeOutliersIqr(values)
    if not cleaned:
        cleaned = values

    # 최근 가중 평균 (최근일수록 높은 가중치)
    # 2개: [0.35, 0.65], 3개: [0.15, 0.30, 0.55], 4개: [0.10, 0.15, 0.30, 0.45], 5+개: [0.05, 0.10, 0.15, 0.25, 0.45]
    n = len(cleaned)
    if n == 2:
        weights = [0.35, 0.65]
    elif n == 3:
        weights = [0.15, 0.30, 0.55]
    elif n == 4:
        weights = [0.10, 0.15, 0.30, 0.45]
    else:
        # 5+ 데이터: 마지막 5개만 사용
        cleaned = cleaned[-5:]
        weights = [0.05, 0.10, 0.15, 0.25, 0.45]
        n = len(cleaned)
        weights = weights[-n:]

    # 가중치 정규화
    w_sum = sum(weights)
    weights = [w / w_sum for w in weights]

    weighted_val = sum(v * w for v, w in zip(cleaned, weights))

    # 트렌드: 마지막 3년 평균 - 처음 3년 평균 → 연간 기울기
    trend = 0.0
    if n >= 3:
        first_half = cleaned[: max(1, n // 2)]
        second_half = cleaned[max(1, n // 2) :]
        avg_first = sum(first_half) / len(first_half)
        avg_second = sum(second_half) / len(second_half)
        span = max(1, n - 1)
        trend = (avg_second - avg_first) / span

    return weighted_val, trend


def _annualTtmValues(series: dict, sj: str, key: str, n: int) -> list[float | None]:
    """최근 N년의 4분기 합(오래된 해부터). 분기가 하나라도 없는 해는 None 으로 두어 계정 사이의 연도를 맞춘다."""
    vals = series.get(sj, {}).get(key, [])
    results: list[float | None] = []
    for end in range(len(vals), 3, -4):
        chunk = vals[end - 4 : end]
        results.append(None if any(v is None for v in chunk) else sum(chunk))
        if len(results) >= n:
            break
    results.reverse()
    return results if any(v is not None for v in results) else []


def _annualLatestValues(series: dict, sj: str, key: str, n: int) -> list[float | None]:
    """최근 N년의 마지막 잔액(오래된 해부터). 잔액이 없는 해는 None 으로 둔다."""
    vals = series.get(sj, {}).get(key, [])
    results: list[float | None] = []
    for end in range(len(vals), 3, -4):
        results.append(next((v for v in reversed(vals[end - 4 : end]) if v is not None), None))
        if len(results) >= n:
            break
    results.reverse()
    return results if any(v is not None for v in results) else []


def _safeRatioList(
    numVals: Sequence[float | None], denVals: Sequence[float | None], *, pct: bool = True
) -> list[float]:
    """같은 연도끼리 나눈 비율 리스트 (% 변환 옵션)."""
    scale = 100 if pct else 1
    return [n / d * scale for n, d in zip(numVals, denVals) if n is not None and d and abs(d) > 1e-12]


# ══════════════════════════════════════
# 과거 비율 추출
# ══════════════════════════════════════


def _ehrCollectSeries(series: dict, n: int) -> dict[str, list]:
    """IS/CF/BS 10+ 계정 시계열 일괄 수집. 반환: {key: list[float]}."""

    def ttm(sj: str, acc: str) -> list:
        """주제 sj·계정 acc 의 TTM 시계열 n 개.

        Requires:
            상위 series dict 와 n 이 클로저로 캡쳐.

        Raises:
            없음.

        Example:
            >>> ttm("IS", "sales")
            [..., ...]
        """
        return _annualTtmValues(series, sj, acc, n)

    def bs(acc: str) -> list:
        """BS 계정 acc 의 연말 잔액 시계열 n 개.

        Requires:
            series dict 안에 BS 슬롯 존재.

        Raises:
            없음.

        Example:
            >>> bs("current_assets")
            [..., ...]
        """
        return _annualLatestValues(series, "BS", acc, n)

    return {
        "rev": ttm("IS", "sales"),
        "gp": ttm("IS", "gross_profit"),
        "sga": ttm("IS", "selling_and_administrative_expenses"),
        "pbt": ttm("IS", "profit_before_tax"),
        "tax": ttm("IS", "income_tax_expense") or ttm("IS", "income_taxes"),
        "fc": ttm("IS", "finance_costs") or ttm("IS", "interest_expense"),
        "ni": ttm("IS", "net_profit") or ttm("IS", "net_income"),
        "op": ttm("IS", "operating_profit") or ttm("IS", "operating_income"),
        "dep": (
            ttm("CF", "depreciation_and_amortization")
            or ttm("CF", "depreciation_cf")
            or ttm("IS", "depreciation_and_amortization")
            or ttm("IS", "depreciation")
        ),
        "capex": ttm("CF", "purchase_of_property_plant_and_equipment"),
        "div": ttm("CF", "dividends_paid"),
        "ca": bs("current_assets"),
        "cl": bs("current_liabilities"),
        "cash": bs("cash_and_cash_equivalents"),
        "stb": bs("shortterm_borrowings"),
        "ltb": bs("longterm_borrowings"),
        "bond": bs("debentures"),
        "ar": bs("trade_receivables") or bs("trade_and_other_receivables"),
        "inv": bs("inventories"),
        "ap": bs("trade_payables") or bs("trade_and_other_payables"),
    }


def _ehrFillCostStructure(s: dict) -> bool:
    """매출총이익이나 판관비를 구분하지 않는 회사의 비용을 관측한 영업이익에 맞춘다. 반환: 영업이익으로 채웠는지."""
    op = s["op"]
    if not op or (s["gp"] and s["sga"]):
        return False
    if s["gp"]:
        s["sga"] = [g - o if g is not None and o is not None else None for g, o in zip(s["gp"], op)]
    else:
        s["sga"] = s["sga"] or [0.0] * len(op)
        s["gp"] = [o + c if o is not None and c is not None else None for o, c in zip(op, s["sga"])]
    return True


def _ehrDepInSga(s: dict) -> bool:
    """K-IFRS IS 구조 감지 — D&A 가 SGA 에 포함되었는지 (최근 3년 gap<2%p)."""
    rows = [
        (gp, sga, op, rev)
        for gp, sga, op, rev in zip(s["gp"], s["sga"], s["op"], s["rev"])
        if None not in (gp, sga, op, rev) and rev > 0
    ][-3:]
    matches = sum(1 for gp, sga, op, rev in rows if abs((gp - sga - op) / rev) * 100 < 2.0)
    return bool(rows) and matches >= max(1, len(rows) - 1)


def _ehrInterestRate(s: dict) -> float:
    """FC / 총차입금 가중 비율. 기본 4%."""
    ratios: list[float] = []
    for i, cost in enumerate(s["fc"]):
        debt = sum(row[i] or 0 for row in (s["stb"], s["ltb"], s["bond"]) if i < len(row))
        if cost and debt > 0 and 0 < abs(cost) / debt * 100 < 30:
            ratios.append(abs(cost) / debt * 100)
    return _weightedRatio(ratios)[0] if ratios else 4.0


def _ehrNwcRatio(s: dict, trends: dict, ranges: dict) -> float:
    """순운전자본 / 매출 가중 비율. 기본 10%."""
    nwc = [ca - cl - cash if None not in (ca, cl, cash) else None for ca, cl, cash in zip(s["ca"], s["cl"], s["cash"])]
    return _ehrWeightedOrDefault(_safeRatioList(nwc, s["rev"]), 10.0, trends, ranges, "nwc_to_revenue")


def _ehrPayoutRatio(s: dict) -> float:
    """배당성향 가중 비율 (0 < p < 200). 기본 0%."""
    payouts = [abs(dv) / ni * 100 for dv, ni in zip(s["div"], s["ni"]) if ni and ni > 0 and dv]
    payouts = [p for p in payouts if 0 < p < 200]
    return _weightedRatio(payouts)[0] if payouts else 0.0


def _ehrWeightedOrDefault(ratios: list[float], default: float, trends: dict, ranges: dict, key: str) -> float:
    """가중 비율. 비어 있으면 default. 추세와 관측 범위는 key 로 저장한다."""
    if not ratios:
        return default
    val, trends[key] = _weightedRatio(ratios)
    observed = _removeOutliersIqr(ratios) or ratios
    ranges[key] = (min(observed), max(observed))
    return val


def _ehrDepreciationRatio(s: dict, capexRatio: float, trends: dict, ranges: dict) -> tuple[float, list[str]]:
    """감가상각/매출 비율 계산 — D&A 시계열 없으면 CAPEX×80% 추정. 반환: (비율, warnings)."""
    depreciation = _safeRatioList(s["dep"], s["rev"])
    if depreciation:
        return _ehrWeightedOrDefault(depreciation, 3.0, trends, ranges, "depreciation_ratio"), []
    ratio = capexRatio * 0.8
    if "capex_to_revenue" in trends:
        trends["depreciation_ratio"] = trends["capex_to_revenue"] * 0.8
        low, high = ranges["capex_to_revenue"]
        ranges["depreciation_ratio"] = (low * 0.8, high * 0.8)
    return ratio, [f"감가상각 데이터 없음. CAPEX×80% 추정 ({ratio:.1f}%)"]


def _olsFixedVar(y: Sequence[float | None], x: Sequence[float | None]) -> tuple[float, float, float] | None:
    """비용 y 를 매출 x 에 회귀: y = fixed + varRatio*x. 반환 (fixed, varRatio, r2) 또는 None.

    영업레버리지 분해(06 D5)의 코어. 표본<4·기울기 밖([0,1])·저적합(R2<0.7)·고정비 음수는
    None 반환(호출자가 순변동비로 폴백). 순수 최소자승(numpy 불요, stdlib 만).
    """
    pairs = [(xi, yi) for xi, yi in zip(x, y) if xi is not None and yi is not None and xi > 0]
    n = len(pairs)
    if n < 4:
        return None
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((xi - mx) ** 2 for xi in xs)
    sxy = sum((xi - mx) * (yi - my) for xi, yi in zip(xs, ys))
    if sxx <= 0:
        return None
    slope = sxy / sxx
    intercept = my - slope * mx
    syy = sum((yi - my) ** 2 for yi in ys)
    r2 = (sxy * sxy / (sxx * syy)) if syy > 0 else 0.0
    # 변동비율은 (0,1], 고정비 음수 불가, 적합도 게이트
    if not (0.0 < slope <= 1.0) or intercept < 0 or r2 < 0.7:
        return None
    return intercept, slope, r2


def _ehrOperatingLeverage(s: dict) -> dict:
    """원가·판관비 고정+변동 분해 (06 D5). 둘 다 신뢰가능해야 oplev_reliable=True.

    cogs = rev - gp 를 매출에 회귀, sga 를 매출에 회귀. 하나라도 실패하면 비활성(폴백).
    """
    rev = s.get("rev") or []
    gp = s.get("gp") or []
    sga = s.get("sga") or []
    if not rev or not gp or not sga:
        return {"oplev_reliable": False}
    m = min(len(rev), len(gp), len(sga))
    cogs = [(rev[i] - gp[i]) if (rev[i] is not None and gp[i] is not None) else None for i in range(m)]
    cogsFit = _olsFixedVar(cogs, rev[:m])
    sgaFit = _olsFixedVar(sga[:m], rev[:m])
    if cogsFit is None or sgaFit is None:
        return {"oplev_reliable": False}
    return {
        "cogs_fixed": cogsFit[0],
        "cogs_var_ratio": cogsFit[1],
        "sga_fixed": sgaFit[0],
        "sga_var_ratio": sgaFit[1],
        "oplev_reliable": True,
    }


def _ehrMissingInputs(s: dict, costFromOperatingProfit: bool) -> list[str]:
    """공시에서 확인하지 못해 추정값이나 기본값을 적용한 입력의 이름."""
    missing = [] if costFromOperatingProfit else [n for n, k in (("매출총이익", "gp"), ("판관비", "sga")) if not s[k]]
    return missing + [
        label
        for label, keys in (
            ("설비투자", ("capex",)),
            ("감가상각비", ("dep",)),
            ("법인세", ("tax", "pbt")),
            ("운전자본", ("ar", "inv", "ap")),
        )
        if (not any(s[k] for k in keys) if label == "운전자본" else not all(s[k] for k in keys))
    ]


def _ehrConfidence(actualYears: int, missing: list[str]) -> str:
    """과거 비율 신뢰도. 4년 이상이고 추정한 입력이 없을 때만 high 이다."""
    if actualYears >= 4 and not missing:
        return "high"
    return "medium" if actualYears >= 2 and len(missing) <= 1 else "low"


def _ehrBuildWarnings(s: dict, actualYears: int, costFromOperatingProfit: bool) -> list[str]:
    """기본값 사용 / 저신뢰 경고 문자열 리스트."""
    warnings: list[str] = []
    if actualYears < 2:
        warnings.append("과거 데이터 2년 미만 — 비율 신뢰도 낮음")
    if costFromOperatingProfit:
        warnings.append("매출총이익과 판관비를 구분하지 않는 공시. 영업이익률로 비용 구조 계산")
    if not s["gp"]:
        warnings.append("매출총이익 데이터 없음 — 기본값 30% 사용")
    if not s["sga"]:
        warnings.append("판관비 데이터 없음 — 기본값 15% 사용")
    if not s["capex"]:
        warnings.append("CAPEX 데이터 없음 — 기본값 5% 사용")
    return warnings


def extractHistoricalRatios(
    series: dict,
    years: int = 5,
) -> HistoricalRatios:
    """과거 시계열에서 구조적 비율을 중위값으로 추출 orchestrator (Q3.1f split).

    Capabilities:
        - 11 개 구조 비율 (gm/sga/tax/dep/int/nwc/capex/div/ar/inv/ap) 추출.

    Guide:
        proforma forecast 입력으로 쓰는 안정 비율 셋트.

    When:
        forecast 빌드 직전, 과거 비율 골격이 필요할 때.

    How:
        series 시계열 → _ehrCollectSeries → 각 ehr 헬퍼 가중평균.

    Requires:
        series dict 에 IS/CF/BS 슬롯 ≥ 2 년.

    Raises:
        없음 (부재 시 default + warnings).

    Example:
        >>> extractHistoricalRatios(series, years=5).gross_margin
        35.0

    See Also:
        - buildBaselineForecast : 본 비율 소비
        - calcScenarioSensitivity : 비율 변형 민감도

    AIContext:
        AI proforma 답변에서 "최근 5 년 평균 마진" 인용에 사용.

    Parameters
    ----------
    series : dict
        {sjDiv: {accountNm: list[float]}} 형태의 시계열.
    years : int
        과거 몇 년치를 사용할지 (기본 5).

    Returns
    -------
    HistoricalRatios
        gross_margin/sga_ratio/effective_tax_rate/depreciation_ratio/
        interest_rate_on_debt/nwc_to_revenue/capex_to_revenue/dividend_payout/
        receivables_to_revenue/inventory_to_revenue/payables_to_revenue (모두 %)
        years_used : int, confidence : str, dep_in_sga : bool,
        warnings : list[str], trends : dict[str, float]
    """
    s = _ehrCollectSeries(series, years)
    costFromOperatingProfit = _ehrFillCostStructure(s)
    trends: dict[str, float] = {}
    ranges: dict[str, tuple[float, float]] = {}
    actualYears = sum(1 for v in s["rev"] if v is not None)

    def _weighted(values: list[float], default: float, key: str) -> float:
        return _ehrWeightedOrDefault(values, default, trends, ranges, key)

    gross_margin = _weighted(_safeRatioList(s["gp"], s["rev"]), 30.0, "gross_margin")
    sga_ratio = _weighted(_safeRatioList(s["sga"], s["rev"]), 15.0, "sga_ratio")
    capex = [abs(c) if c is not None else None for c in s["capex"]]
    capexRatio = _weighted(_safeRatioList(capex, s["rev"]), 5.0, "capex_to_revenue")

    dep_ratio, warnings_extra = _ehrDepreciationRatio(s, capexRatio, trends, ranges)
    dep_in_sga = _ehrDepInSga(s)
    if dep_in_sga:
        warnings_extra.append("IS 구조 감지: D&A가 SGA에 포함 — 별도 차감 생략 (EBITDA 계산에만 사용)")

    taxRatios = [t for t in _safeRatioList(s["tax"], s["pbt"]) if 0 < t < 50]
    effective_tax = _weighted(taxRatios, 22.0, "effective_tax_rate")

    interest_rate = _ehrInterestRate(s)
    nwc_ratio = _ehrNwcRatio(s, trends, ranges)

    ar_list = _safeRatioList(s["ar"], s["rev"])
    inv_list = _safeRatioList(s["inv"], s["rev"])
    ap_list = _safeRatioList(s["ap"], s["rev"])
    ar_ratio = _weightedRatio(ar_list)[0] if ar_list else 15.0
    inv_ratio = _weightedRatio(inv_list)[0] if inv_list else 10.0
    ap_ratio = _weightedRatio(ap_list)[0] if ap_list else 8.0

    payout = _ehrPayoutRatio(s)
    missing = _ehrMissingInputs(s, costFromOperatingProfit)
    confidence = _ehrConfidence(actualYears, missing)
    warnings = _ehrBuildWarnings(s, actualYears, costFromOperatingProfit) + warnings_extra
    # v4: 영업레버리지 분해 (D&A가 SGA에 포함되면 고정비 이중반영 우려로 비활성)
    oplev = {"oplev_reliable": False} if dep_in_sga else _ehrOperatingLeverage(s)
    if oplev.get("oplev_reliable"):
        warnings.append("영업레버리지 분해 적용 (원가·판관비 고정+변동)")

    return HistoricalRatios(
        gross_margin=gross_margin,
        sga_ratio=sga_ratio,
        effective_tax_rate=effective_tax,
        depreciation_ratio=dep_ratio,
        interest_rate_on_debt=interest_rate,
        nwc_to_revenue=nwc_ratio,
        capex_to_revenue=capexRatio,
        dividend_payout=payout,
        receivables_to_revenue=ar_ratio,
        inventory_to_revenue=inv_ratio,
        payables_to_revenue=ap_ratio,
        years_used=actualYears,
        confidence=confidence,
        dep_in_sga=dep_in_sga,
        warnings=warnings,
        trends=trends,
        ranges=ranges,
        missingInputs=missing,
        cogs_fixed=oplev.get("cogs_fixed", 0.0),
        cogs_var_ratio=oplev.get("cogs_var_ratio", 0.0),
        sga_fixed=oplev.get("sga_fixed", 0.0),
        sga_var_ratio=oplev.get("sga_var_ratio", 0.0),
        oplev_reliable=oplev.get("oplev_reliable", False),
    )


# ══════════════════════════════════════
# 개별 Beta (주가 수익률 회귀)
# ══════════════════════════════════════


# 회사 고유 WACC
# ══════════════════════════════════════


# ══════════════════════════════════════
# 3-Statement Pro-Forma 생성
# ══════════════════════════════════════


# 분리된 깊이 (BC re-export)
from dartlab.analysis.financial._proformaCore import (  # noqa: E402, F401
    _extractBaseYear,
    _fetchBeta,
    _fetchBetaStats,
    _resolveCountryFromCurrency,
    buildProforma,
    computeCompanyWacc,
)
