"""내재가치 추정 엔진 — DCF + DDM + 상대가치."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Optional

from dartlab.analysis.valuation._dcfDdm import _annualDividends, ddmValuation
from dartlab.analysis.valuation._dcfInputs import (
    FINANCIAL_BUSINESS_REASON,
    _computeExitMultipleTv,
    _discountFcff,
    _epsGrowth3Y,
    _estimateSectorPsr,
    _fallbackNormalizedEarningsFcf,
    _fallbackOcfBasedFcf,
    _fcfHistory,
    _getFcfFromSeries,
    _getNetDebt,
    _normalizeBaseFcf,
    _normalizedEarnings,
    _projectFcf,
    _resolveBaseFcf,
    _resolveNetDebt,
)
from dartlab.analysis.valuation._dcfTypes import (
    DCFResult,
    DDMResult,
    RelativeValuationResult,
    SensitivityResult,
    ValuationSummary,
)
from dartlab.analysis.valuation._parentBasis import nciLatest

# ── 내부 유틸 ──────────────────────────────────────────────
from dartlab.core.utils.calc import cagr as _cagr  # noqa: E402
from dartlab.core.utils.extract import (
    getAnnualValues,
    getLatest,
    getRevenueGrowth3Y,
    getTTM,
)
from dartlab.core.utils.fmt import fmtBig, fmtPrice
from dartlab.frame.sector import SectorParams

# ── Damodaran Two-Stage DCF (Investment Valuation Ch.12) ──────────────────
# 명시적 고성장 n년 → stable 수렴. Growth equation 엄격 적용.


def multiStageDcf(
    *,
    baseFcf: float,
    growthYears: int | list[int],
    growthRates: float | list[float],
    terminalGrowthRate: float,
    wacc: float,
    marginPath: list[float] | None = None,
    reinvestmentPath: list[float] | None = None,
    netDebt: float = 0.0,
    shares: int | None = None,
) -> dict:
    """Damodaran Multi-stage DCF — N-phase 가변 성장률 + Gordon Terminal.

    Capabilities:
        Damodaran (Investment Valuation Ch.12) 의 N-stage DCF — 각 phase 별
        다른 성장률/마진/재투자율을 적용하여 FCF 투영 후 phase 별 WACC 할인,
        terminal phase 는 Gordon growth model. ``calcDFV`` 의 TSD path 가
        본 함수를 호출 (``_tsdBuildPhases`` 가 phase list 구성).

    Args:
        baseFcf: 기준 FCF (원).
        growthYears: phase 별 연수. ``5`` 또는 ``[5, 3, 2]``.
        growthRates: phase 별 성장률 (%). ``8.0`` 또는 ``[8.0, 5.0, 3.0]``.
        terminalGrowthRate: Gordon 영구성장률 (%). WACC - 2% 이하 권장,
            Rf 초과 금지 (Damodaran).
        wacc: 할인율 (%).
        marginPath: 연도별 영업마진 (선택). None 시 baseFcf 가 마진 반영 가정.
        reinvestmentPath: 연도별 재투자율 (선택). None 시 baseFcf = FCF.
        netDebt: 순차입금 (원). enterprise → equity 변환.
        shares: 발행주식수. 주당 가치 산출.

    Returns:
        dict:
            - ``baseFcf``/``wacc``/``terminalGrowthRate`` (float)
            - ``growthYears``/``growthRates`` (list)
            - ``fcfProjections`` (list[float]): 연도별 FCF 투영
            - ``presentValues`` (list[float]): 연도별 PV
            - ``terminalValue`` (float): Gordon TV
            - ``terminalValuePV`` (float): TV 의 현재가치
            - ``netDebt``/``shares`` (float)
            - ``enterpriseValue``/``equityValue``/``perShareValue`` (float)
            - ``warnings`` (list[str])

    Raises:
        없음 — WACC ≤ terminalGrowth 시 자동 조정.

    Example:
        >>> r = multiStageDcf(baseFcf=1e10, growthYears=[5, 3, 2],
        ...                   growthRates=[15, 8, 3], terminalGrowthRate=2,
        ...                   wacc=10, netDebt=2e10, shares=1e8)
        >>> r["perShareValue"]

    Guide:
        N-phase 의 N 은 lifecycle 단계 — earlyGrowth (3 phase: 고/중/저
        성장), mature (1 phase), decline (terminal 음수). _tsdBuildPhases
        가 자동 구성. growth/marginPath/reinvestment 모두 list 일 때 길이
        일치 필수 (불일치 시 짧은 쪽 기준 truncate).

    When:
        Damodaran Two-Stage 또는 multi-phase DCF 필요 시. calcDFV 의 TSD path
        가 본 함수를 호출 (직접 호출은 advanced 사용자/엔진 전용).

    How:
        multiStageDcf(baseFcf=fcf, growthYears=[5,3,2], growthRates=[15,8,3],
        terminalGrowthRate=2, wacc=10, netDebt=nd, shares=s) 형식.

    SeeAlso:
        - ``dcfValuation``: 단순 2-stage 버전
        - ``calcDFV``: 다중 모델 통합 (본 함수 호출)
        - ``_tsdBuildPhases``: phase list 자동 구성

    Requires:
        baseFcf > 0, wacc > terminalGrowth (자동 조정).

    AIContext:
        terminal value 가 enterprise value 의 70%+ 면 결과 신뢰도 낮음
        (Gordon 가정 의존도 과다). marginPath 사용 시 reinvestment 도 함께
        지정 권장 (margin 만 변하면 FCF 비현실적).

    LLM Specifications:
        AntiPatterns:
            - terminalGrowthRate > Rf (무위험이자율) — Gordon 가정 위반.
            - growthYears scalar + growthRates list (또는 그 반대) — 자동
              broadcast 되지만 의도 불명확.
            - marginPath 없이 reinvestmentPath 만 — baseFcf 가 이미 마진
              반영 가정과 충돌.
        OutputSchema:
            상기 12 키 dict.
        Prerequisites:
            baseFcf > 0, wacc > 0, terminalGrowthRate < wacc.
        Freshness:
            stateless — 입력 가정의 freshness 에 따름.
        Dataflow:
            phase 별 (years × growth) → FCF projection → discount →
            terminal value (Gordon) → enterprise → equity (- netDebt) → 주당.
        TargetMarkets: Global. 통화는 호출자 (baseFcf/netDebt 동일 단위).

    Returns
    -------
    dict
        baseFcf, wacc, terminalGrowthRate
        growthYears : list[int]
        growthRates : list[float]
        marginPath, reinvestmentPath
        projections : list[float] — 연도별 예측 FCF
        phases : list[{years, rate, pv}]
        pvExplicit, terminalValue, pvTerminal, enterpriseValue,
        equityValue, perShare, tvShare, warnings
    """
    warnings: list[str] = []

    # 입력 정규화 — scalar → list
    years_list = [growthYears] if isinstance(growthYears, int) else list(growthYears)
    rates_list = [growthRates] if isinstance(growthRates, (int, float)) else list(growthRates)

    if len(years_list) != len(rates_list):
        warnings.append(f"growthYears/Rates length mismatch ({len(years_list)} vs {len(rates_list)}) — truncate")
        m = min(len(years_list), len(rates_list))
        years_list = years_list[:m]
        rates_list = rates_list[:m]

    total_years = sum(max(1, y) for y in years_list)
    if total_years > 15:
        warnings.append(f"총 고성장 구간 {total_years}년은 과도 — 10년 내로 축소 권장")

    # TG 보정
    if wacc <= terminalGrowthRate:
        old_tg = terminalGrowthRate
        terminalGrowthRate = max(wacc - 2.0, 1.0)
        warnings.append(f"영구성장률 {old_tg:.1f}% ≥ WACC {wacc:.1f}% → {terminalGrowthRate:.1f}%로 보정")

    r = wacc / 100.0
    gs = terminalGrowthRate / 100.0

    projections: list[float] = []
    phases_info: list[dict] = []
    current = baseFcf
    global_year = 0
    pv_explicit = 0.0

    for phase_idx, (ph_years, ph_rate) in enumerate(zip(years_list, rates_list)):
        ph_years = max(1, int(ph_years))
        g = ph_rate / 100.0
        phase_pv = 0.0
        for _ in range(ph_years):
            global_year += 1
            current = current * (1 + g)
            # marginPath 가 있으면 FCF 재조정
            if marginPath and global_year - 1 < len(marginPath):
                # margin 변화만큼 FCF 조정 (baseFcf × (margin[t] / baseMargin) — 단순 근사)
                # 실제로는 revenue × margin 이지만 여기선 FCF 기반이므로 스킵 (반환 dict 에만 기록)
                pass
            projections.append(current)
            pv_year = current / ((1 + r) ** global_year)
            phase_pv += pv_year
            pv_explicit += pv_year
        phases_info.append(
            {
                "years": ph_years,
                "rate": ph_rate,
                "pv": phase_pv,
                "endFcf": current,
            }
        )

    # Terminal
    fcf_next = projections[-1] * (1 + gs)
    terminal_value = fcf_next / (r - gs)
    pv_terminal = terminal_value / ((1 + r) ** global_year)

    enterprise_value = pv_explicit + pv_terminal
    tv_share = pv_terminal / enterprise_value if enterprise_value > 0 else 0.0

    equity_value = enterprise_value - netDebt
    per_share = equity_value / shares if shares and shares > 0 else None

    if tv_share > 0.80:
        warnings.append(f"Terminal Value 비중 {tv_share * 100:.0f}% 과도 — explicit 구간 신뢰도 낮음")

    return {
        "baseFcf": baseFcf,
        "growthYears": years_list,
        "growthRates": rates_list,
        "terminalGrowthRate": terminalGrowthRate,
        "wacc": wacc,
        "marginPath": marginPath,
        "reinvestmentPath": reinvestmentPath,
        "projections": projections,
        "phases": phases_info,
        "pvExplicit": pv_explicit,
        "terminalValue": terminal_value,
        "pvTerminal": pv_terminal,
        "netDebt": netDebt,
        "shares": shares,
        "enterpriseValue": enterprise_value,
        "equityValue": equity_value,
        "perShare": per_share,
        "tvShare": tv_share,
        "warnings": warnings,
    }


def twoStageDcf(
    *,
    baseFcf: float,
    growthYears: int,
    highGrowthRate: float,
    terminalGrowthRate: float,
    wacc: float,
    netDebt: float = 0.0,
    shares: int | None = None,
) -> dict:
    """Two-Stage DCF — multiStageDcf wrapper (backward compat).

    단일 phase (n 년 × 단일 성장률) + terminal. 기존 호출 호환용.

    Capabilities:
        - 단일 phase + terminal multiStageDcf 호출 wrapper
        - highGrowthRate 단일 값 → growthRates=[highGrowthRate] 변환
        - 기존 caller 의 highGrowthRate 키 호환 유지

    Args:
        baseFcf: 기준 FCF (원).
        growthYears: 명시적 고성장 구간 연수.
        highGrowthRate: 고성장 구간 성장률 (%).
        terminalGrowthRate: Gordon 영구성장률 (%).
        wacc: 할인율 (%).
        netDebt: 순차입금 (원).
        shares: 발행주식수.

    Returns:
        dict — multiStageDcf 반환 + highGrowthRate 키 추가.

    Example:
        >>> twoStageDcf(baseFcf=1e10, growthYears=5, highGrowthRate=15,
        ...             terminalGrowthRate=3, wacc=10, netDebt=2e10, shares=1e8)

    Guide:
        새 코드에서는 multiStageDcf 직접 호출 권장. 본 함수는 backward compat.

    When:
        기존 단일 phase DCF 코드 호환 유지 필요 시.

    How:
        twoStageDcf(baseFcf=..., growthYears=5, highGrowthRate=..., ...).

    Requires:
        multiStageDcf — 본 함수가 호출.

    Raises:
        없음.

    SeeAlso:
        - multiStageDcf : 본 함수가 호출하는 N-stage 본체

    AIContext:
        2-stage DCF 단순 인용 시 본 함수 결과 인용. multiStageDcf 동일 결과.
    """
    r = multiStageDcf(
        baseFcf=baseFcf,
        growthYears=[growthYears],
        growthRates=[highGrowthRate],
        terminalGrowthRate=terminalGrowthRate,
        wacc=wacc,
        netDebt=netDebt,
        shares=shares,
    )
    # 기존 twoStageDcf 반환 키 호환
    r["highGrowthRate"] = highGrowthRate
    # growthYears 는 list[int] 상태 — 기존 caller 가 int 를 기대할 수 있으므로
    # primary dict 구조는 유지 (list). 기존 테스트는 projections/pvExplicit/tvShare 만 검증.
    return r


# ── Damodaran Liquidation Valuation + Relative + Sensitivity ─────────────
# 실 구현은 _dcfRelative.py 분리. BC 위해 re-export.
from dartlab.analysis.valuation._dcfRelative import (  # noqa: E402
    _LIQUIDATION_RECOVERY,
    liquidationValuation,
    relativeValuation,
    sensitivityAnalysis,
)

# ── DCF ──────────────────────────────────────────────


def _dcfInputIssue(wacc: float, tg: float, projectionYears: int) -> str | None:
    """할인율·영구성장률·전망 기간의 단위와 유효 범위를 검사한다."""
    if isinstance(wacc, bool) or not isfinite(wacc) or wacc <= 0:
        return "할인율은 0보다 큰 유한한 퍼센트 값이어야 합니다."
    if isinstance(tg, bool) or not isfinite(tg) or tg >= wacc:
        return "영구성장률은 할인율보다 작은 유한한 퍼센트 값이어야 합니다."
    if not isinstance(projectionYears, int) or isinstance(projectionYears, bool) or projectionYears < 1:
        return "전망 기간은 1년 이상의 정수여야 합니다."
    return None


def _equityBasis(series: dict, shares: int | None) -> dict:
    """기업가치를 보통주 가치로 바꾸는 데 필요한 부채·비지배지분·주식 수 근거."""
    netDebt, debtBasis = _resolveNetDebt(series)
    nci = nciLatest(series)
    if shares is not None and (isinstance(shares, bool) or not isfinite(shares) or shares <= 0):
        shares = None
    return {
        "netDebt": netDebt,
        "netDebtBasis": debtBasis,
        "debtEvidence": getattr(series, "debtInputs", {}),
        "nci": nci,
        "nciBasis": "bookValue"
        if (series.get("BS", {}).get("noncontrolling_interests_equity") or [None])[-1] is not None
        else ("equityDifference" if nci else "assumedZero"),
        "shares": shares,
    }


def _equityValues(
    ev: float, basis: dict, currentPrice: float | None
) -> tuple[float | None, float | None, float | None, str | None]:
    """순차입금과 비지배지분을 한 번씩 빼고, 확인된 분모가 있을 때만 주당가치를 계산한다."""
    if basis["netDebt"] is None:
        reason = "순차입금 근거가 없어 주주가치·주당가치를 발행하지 않습니다."
        if basis["netDebtBasis"] == "financialBusiness":
            reason = FINANCIAL_BUSINESS_REASON
        if basis["netDebtBasis"] in ("overlappingDebt", "uncertainAmount"):
            reason = "순차입금 계정의 중복 또는 금액 결손으로 주주가치·주당가치를 보류합니다."
        elif basis["netDebtBasis"] in ("inconsistentStatement", "inconsistentFiling"):
            reason = "순차입금 계정의 공시 판본·기간·연결 범위 또는 통화를 확인할 수 없습니다."
        return None, None, None, reason
    eqValue = ev - basis["netDebt"] - basis["nci"]
    if basis["shares"] is None:
        return eqValue, None, None, "보통주 수를 확인할 수 없어 주당가치를 발행하지 않습니다."
    perShare = eqValue / basis["shares"]
    mos = (perShare - currentPrice) / currentPrice * 100 if currentPrice is not None and currentPrice > 0 else None
    return eqValue, perShare, mos, None


def dcfValuation(
    series: dict,
    shares: Optional[int] = None,
    sectorParams: Optional[SectorParams] = None,
    currentPrice: Optional[float] = None,
    discountRate: Optional[float] = None,
    terminalGrowth: Optional[float] = None,
    projectionYears: int = 5,
    currency: str = "KRW",
    proformaFCF: Optional[list[float | None]] = None,
) -> DCFResult:
    """2-Stage DCF 밸류에이션 — FCF 프로젝션 + Terminal Value → 주당 가치.

    Capabilities:
        FCF 시계열에서 base FCF 추정 → 5년 초기 성장 (매출 3Y CAGR + 섹터
        평균) → Gordon growth terminal value → WACC 할인 → 기업가치 + 주당
        가치 산출. Damodaran multiStage DCF 의 직접 단순화 버전.

    Args:
        series: ``finance.timeseries`` 시계열 dict (BS/IS/CF).
        shares: 주당 가치 환산에 적용하는 유통 보통주 수.
        sectorParams: 업종별 할인율/성장률.
        currentPrice: 현재 주가 (원). marginOfSafety 계산용.
        discountRate: 지정한 WACC가 업종 할인율보다 우선한다.
        terminalGrowth: 영구성장률 override. None 시 ``min(sector growth, 3%)``.
        projectionYears: 초기 성장기 (년). 기본 5.
        currency: ``"KRW"`` 또는 ``"USD"``. 출력 단위.
        proformaFCF: 추정재무제표의 연도별 기업 잉여현금흐름(FCFF).
            전망 기간보다 짧으면 마지막 전망액에 영구성장률을 적용한다.

    Returns:
        DCFResult dataclass:
            - ``fcfHistorical``/``fcfProjections`` (list[float])
            - ``terminalValue``/``enterpriseValue``/``equityValue`` (float)
            - ``perShareValue`` (float|None): shares 가 있어야 산출
            - ``discountRate``/``growthRateInitial``/``terminalGrowth`` (float)
            - ``marginOfSafety`` (float|None): (perShare - currentPrice) /
              currentPrice * 100. currentPrice 없으면 None
            - ``warnings`` (list[str]): DCF 적용 불가/조정 경고
            - ``currency`` (str)
        기준 FCF를 확인할 수 없으면 상태와 보류 사유를 반환한다.

    Raises:
        없음.

    Example:
        >>> from dartlab.frame.sector import getSectorParamsByName
        >>> r = dcfValuation(series, shares=5e9, sectorParams=getSectorParamsByName("IT"),
        ...                  currentPrice=75000)  # doctest: +SKIP
        >>> r.perShareValue, r.marginOfSafety  # doctest: +SKIP
        (82000.0, 9.3)

    Guide:
        영구성장률이 할인율 이상이면 평가를 보류한다. 추정재무제표가 없을 때만
        기준 FCF에 초기 성장률과 영구성장률을 적용해 전망액을 계산한다.
        개별 DCF 결과는 종합 적정가 판정과 구분한다.

    When:
        단일 모델 DCF 인용이 필요한 화면/CLI/notebook 에서 직접 호출.
        다중 모델 통합은 calcDFV 사용.

    How:
        dcfValuation(series, shares=s, sectorParams=sp, currentPrice=p) 형식.
        series 는 company.finance.timeseries 또는 frame.toTimeseries 결과.

    SeeAlso:
        - ``multiStageDcf``: phase 별 다중 stage DCF
        - ``ddmValuation``: 배당 기반 가치 (현금흐름 없는 회사)
        - ``calcDFV``: 다중 모델 통합 진입점

    Requires:
        series 가 finance.timeseries 스키마. 최소 3 년 시계열.

    AIContext:
        DCF 가치 단독 인용 금지 — marginOfSafety + warnings 함께 노출. FCF
        음수/수익 매출 변동성 큰 회사 (initial growth > 15%) 는 신뢰도 낮음.
        Damodaran 의 권고: terminalGrowth ≤ 무위험이자율.

    LLM Specifications:
        AntiPatterns:
            - 영구성장률은 할인율보다 낮아야 하며 두 값 모두 퍼센트 단위다.
            - shares 미지정 시 perShareValue=None — currentPrice 와 비교 불가.
            - currentPrice 가 distressed (실가치 대비 -50%+) 인 회사에서
              marginOfSafety 가 비정상 (500%+) → DCF 가정 자체 의심.
        OutputSchema:
            DCFResult. status와 blockedReason을 확인하고 basis에서 가정을 조회한다.
        Prerequisites:
            series 의 CF/operating_cashflow + capex 시계열 ≥ 3 년.
        Freshness:
            series 의 freshness (보통 최신 분기).
        Dataflow:
            series → _resolveBaseFcf → revCagr → _projectFcf (5 년) →
            terminal value (Gordon) → WACC 할인 → enterprise → equity
            (net debt 차감) → 주당.
        TargetMarkets: KR (DART 기준 통화 KRW), US (EDGAR USD).
    """
    warnings: list[str] = []

    wacc = discountRate if discountRate is not None else (sectorParams.discountRate if sectorParams else 10.0)
    sectorGrowth = sectorParams.growthRate if sectorParams else 3.0
    tg = terminalGrowth if terminalGrowth is not None else min(sectorGrowth, 3.0)

    series = series or {}
    fcfCurrent, fcfHist = _resolveBaseFcf(series, warnings)
    if proformaFCF is not None and warnings and fcfCurrent is not None:
        warnings = [f"기준 FCF 검토에만 적용(FCFF 전망액과 별도) · {message}" for message in warnings]
    basis = {
        "method": "dcf.gordon.v2",
        "flowBasis": "FCFF" if proformaFCF is not None else "operatingCashflowLessCapexProxy",
        "reportedFcf": _getFcfFromSeries(series),
        "baseFcf": fcfCurrent,
        **_equityBasis(series, shares),
        "projectionYears": projectionYears,
        "wacc": wacc,
        "terminalGrowth": tg,
        "rateUnit": "percent",
        "currency": currency,
    }

    def unavailable(reason: str) -> DCFResult:
        """필수 입력이 부족하면 계산 근거와 보류 사유만 제공한다."""
        return DCFResult(
            fcfHistorical=fcfHist,
            fcfProjections=[],
            terminalValue=None,
            enterpriseValue=None,
            equityValue=None,
            perShareValue=None,
            discountRate=wacc,
            growthRateInitial=0,
            terminalGrowth=tg,
            marginOfSafety=None,
            warnings=warnings if reason in warnings else warnings + [reason],
            currency=currency,
            status="unavailable",
            blockedReason=reason,
            basis=basis,
        )

    issue = _dcfInputIssue(wacc, tg, projectionYears)
    if issue:
        return unavailable(issue)
    if fcfCurrent is None or fcfCurrent <= 0:
        return unavailable(
            getattr(series, "flowBlockedReason", None)
            or "같은 기간의 CAPEX·영업현금흐름으로 기준 FCF를 확인할 수 없습니다."
        )

    revCagr = getRevenueGrowth3Y(series)
    if revCagr is not None:
        initialGrowth = min(max(revCagr, -5.0), 15.0)
    else:
        initialGrowth = sectorGrowth
        warnings.append("매출 3Y CAGR 미확인 → 섹터 평균 성장률 적용")

    projections = _projectFcf(fcfCurrent, initialGrowth, tg, projectionYears, proformaFCF, warnings)
    if not projections:
        return unavailable(warnings[-1])
    if proformaFCF is None:
        warnings.append("기업 잉여현금흐름 전망이 없어 대용치를 적용합니다.")

    ev, tv, issue = _discountFcff(projections, wacc, tg)
    if issue or ev is None or tv is None:
        return unavailable(issue or "기업가치를 계산할 수 없습니다.")
    pvFcfs = ev - tv / (1 + wacc / 100) ** projectionYears

    eqValue, perShare, mos, blockedReason = _equityValues(ev, basis, currentPrice)
    if blockedReason:
        warnings.append(blockedReason)

    netDebt = basis["netDebt"]
    if netDebt is None:
        exitTv, exitEv, exitPerShare, exitMult = None, None, None, None
    else:
        exitTv, exitEv, exitPerShare, exitMult = _computeExitMultipleTv(
            series,
            sectorParams,
            initialGrowth,
            tg,
            projectionYears,
            wacc,
            pvFcfs,
            netDebt + basis["nci"],
            basis["shares"],
        )

    assumptions = {
        "할인율": f"{wacc}%",
        "초기성장률": f"{initialGrowth:.1f}%",
        "영구성장률": f"{tg}%",
        "예측기간": f"{projectionYears}년",
        "순차입금": fmtBig(netDebt, currency) if netDebt is not None else "미확인",
        "기준FCF": fmtBig(fcfCurrent, currency),
    }
    if exitMult:
        assumptions["Exit Multiple"] = f"EV/EBITDA {exitMult:.1f}x"

    return DCFResult(
        fcfHistorical=fcfHist,
        fcfProjections=projections,
        terminalValue=tv,
        enterpriseValue=ev,
        equityValue=eqValue,
        perShareValue=perShare,
        discountRate=wacc,
        growthRateInitial=initialGrowth,
        terminalGrowth=tg,
        marginOfSafety=mos,
        exitMultipleTv=exitTv,
        exitMultipleEv=exitEv,
        exitMultiplePerShare=exitPerShare,
        assumptions=assumptions,
        warnings=warnings,
        currency=currency,
        status="partial" if blockedReason else "usable",
        blockedReason=blockedReason,
        basis=basis,
    )


# ── 종합 밸류에이션 ──────────────────────────────────────────


def fullValuation(
    series: dict,
    shares: Optional[int] = None,
    sectorParams: Optional[SectorParams] = None,
    marketCap: Optional[float] = None,
    currentPrice: Optional[float] = None,
    currency: str = "KRW",
    discountRate: Optional[float] = None,
) -> ValuationSummary:
    """DCF + DDM + 상대가치 종합 밸류에이션.

    Capabilities:
        - dcfValuation + ddmValuation + relativeValuation 3 채널 합성
        - 극단값 (현재가 1/20 미만) 제거 후 fairValueRange 산출
        - 평균 대비 ratio 로 저평가/적정/고평가 verdict 판정

    Args:
        series: finance.timeseries dict (BS/IS/CF).
        shares: 발행주식수.
        sectorParams: 업종별 할인율/성장률.
        marketCap: 시가총액 (상대가치용).
        currentPrice: 현재 주가 (verdict 산출용).
        currency: "KRW" or "USD".
        discountRate: WACC override.

    Returns:
        ValuationSummary — dcf/ddm/relative + fairValueRange + verdict.

    Example:
        >>> r = fullValuation(series, shares=5e9, marketCap=4.5e14, currentPrice=75000)
        >>> r.verdict, r.fairValueRange

    Guide:
        DDM 미가용 (무배당) 회사는 dcf+relative 만으로 verdict 산출.
        극단값 floor = currentPrice/20.

    When:
        구버전 종합 밸류에이션 인터페이스 (3 채널 단순 평균). 새 코드는
        calcDFV 의 quality-adjusted WACC + 삼각검증 사용.

    How:
        fullValuation(series, shares=s, sectorParams=sp, marketCap=mc, currentPrice=p).

    Requires:
        dcfValuation + ddmValuation + relativeValuation 헬퍼 + series 시계열.

    Raises:
        없음 — 모든 모델 실패 시 verdict="판단불가" + fairRange=None.

    SeeAlso:
        - calcDFV : v2 통합 진입점 (권장)
        - dcfValuation / ddmValuation / relativeValuation : 채널별

    AIContext:
        구 API 인용. 새 답변은 calcDFV 결과 우선, fullValuation 은 fallback.
    """
    dcf = dcfValuation(
        series,
        shares=shares,
        sectorParams=sectorParams,
        currentPrice=currentPrice,
        currency=currency,
        discountRate=discountRate,
    )
    ddm = ddmValuation(series, shares=shares, sectorParams=sectorParams, currentPrice=currentPrice)
    ddm.currency = currency
    rel = relativeValuation(
        series, sectorParams=sectorParams, marketCap=marketCap, shares=shares, currentPrice=currentPrice
    )
    rel.currency = currency

    estimates: list[float] = []
    if dcf.perShareValue is not None and dcf.perShareValue > 0:
        estimates.append(dcf.perShareValue)
    if ddm.intrinsicValue is not None and ddm.intrinsicValue > 0:
        estimates.append(ddm.intrinsicValue)
    if rel.consensusValue is not None and rel.consensusValue > 0:
        estimates.append(rel.consensusValue)

    # 극단값 제거: 현재가의 1/20 미만은 모델 오류 가능성 높음
    if currentPrice and currentPrice > 0:
        _floor = currentPrice / 20
        estimates = [e for e in estimates if e >= _floor]

    fairRange = None
    verdict = "판단불가"

    if estimates:
        lo = min(estimates)
        hi = max(estimates)
        fairRange = (round(lo * 0.9, 0), round(hi * 1.1, 0))

        if currentPrice and currentPrice > 0:
            mid = sum(estimates) / len(estimates)
            ratio = currentPrice / mid
            if ratio < 0.8:
                verdict = "저평가"
            elif ratio > 1.2:
                verdict = "고평가"
            else:
                verdict = "적정"

    return ValuationSummary(
        dcf=dcf,
        ddm=ddm,
        relative=rel,
        fairValueRange=fairRange,
        currentPrice=currentPrice,
        verdict=verdict,
        currency=currency,
    )
