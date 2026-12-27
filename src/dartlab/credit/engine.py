"""신용등급 산출 메인 파이프라인.

Layer 1 (metrics.py) → Layer 2 (scorecard) → Layer 3 (등급 결정)
→ Layer 4 (보고서 생성) 순서로 실행.
"""

from __future__ import annotations

from typing import NamedTuple

from dartlab.credit._engineConfig import _CONFIG, _WEIGHTS
from dartlab.credit._engineFinancial import _evaluateFinancial
from dartlab.credit._engineNotch import _NOTCH_RULES
from dartlab.credit._enginePostAdjust import (
    _CREDIT_SCORE_LEGEND,
    _applyPostAdjustments,
    _applyTimeSeriesSmoothing,
    _blendOFS,
    _explainDivergence,
    _normalizeMetricsForOutput,
)
from dartlab.credit._engineScoring import (
    _calcHistoricalScores,
    _scoreBusinessStability,
    _scoreCashFlow,
    _scoreDisclosureRisk,
    _scoreReliability,
)
from dartlab.credit.features.sectorThresholds import getSectorLabel, getThresholds
from dartlab.credit.scoring.creditScorecard import (
    axisScore,
    cashFlowGrade,
    creditOutlook,
    gradeCategory,
    isInvestmentGrade,
    scoreMetric,
    weightedScore,
)
from dartlab.credit.scoring.metrics import calcAllMetrics

# ═══════════════════════════════════════════════════════════
# 유틸리티
# ═══════════════════════════════════════════════════════════


def _getSectorInfo(company):
    """company.sector에서 (Sector, IndustryGroup) 추출."""
    try:
        si = getattr(company, "sector", None)
        if si is not None:
            return si.sector, si.industryGroup
    except (AttributeError, ImportError):
        pass
    return None, None


def _isFinancial(company) -> bool:
    try:
        sector, _ = _getSectorInfo(company)
        if sector is not None:
            from dartlab.frame.sector import Sector

            return sector == Sector.FINANCIALS
    except (AttributeError, ImportError):
        pass
    return False


def _isHolding(company) -> bool:
    """지주사 판별 - 이름 + 재무 구조 복합 기준.

    1. 이름에 "지주"/"홀딩스"/"Holdings" 포함
    2. 관계기업투자자산/총자산 > holding_investment_ratio (재무 구조 기반)
    """
    name = getattr(company, "corpName", "") or ""
    if any(k in name for k in _CONFIG["holding_keywords"]):
        return True
    try:
        bs = company.select("BS", ["종속기업,관계기업및공동기업투자", "관계기업등지분관련투자자산", "자산총계"])
        if bs is not None and len(bs) > 0:
            from dartlab.core.utils.helpers import toDictBySnakeId

            parsed = toDictBySnakeId(bs)
            if parsed:
                data, periods = parsed
                invest = data.get("종속기업,관계기업및공동기업투자", {}) or data.get("관계기업등지분관련투자자산", {})
                ta = data.get("자산총계", {})
                for p in sorted(periods, reverse=True):
                    inv_val = invest.get(p)
                    ta_val = ta.get(p)
                    if inv_val and ta_val and ta_val > 0:
                        ratio = inv_val / ta_val
                        if ratio > _CONFIG["holding_investment_ratio"]:
                            return True
                        break
    except (TypeError, ValueError, KeyError, AttributeError):
        pass
    return False


def _isCyclical(sector) -> bool:
    if sector is None:
        return False
    try:
        from dartlab.frame.sector import Sector

        return sector in (Sector.ENERGY, Sector.MATERIALS)
    except ImportError:
        return False


def _isCaptiveFinance(totalBorrowing: float, ebitda: float | None, isFinancial: bool) -> bool:
    """캡티브 금융 감지 - D/EBITDA > 15."""
    if isFinancial or ebitda is None or ebitda <= 0 or totalBorrowing <= 0:
        return False
    return totalBorrowing / ebitda > 15


def _isCaptiveByOFS(company, consolidatedBorrowing: float) -> bool:
    """별도재무제표 기반 캡티브 금융 감지.

    연결 차입금 / 별도 차입금 > 10이면 캡티브 금융자회사 존재.
    """
    if consolidatedBorrowing <= 0:
        return False
    try:
        from dartlab.credit.scoring.metrics import calcSeparateMetrics

        sep = calcSeparateMetrics(company)
        if sep is None:
            return False
        sepBorrowing = sep.get("totalBorrowing", 0) or 0
        if sepBorrowing <= 0:
            return consolidatedBorrowing > 1e12
        ratio = consolidatedBorrowing / sepBorrowing
        return ratio > 10
    except (ImportError, TypeError, ValueError, AttributeError):
        return False


# ═══════════════════════════════════════════════════════════
# 메인 진입점
# ═══════════════════════════════════════════════════════════


def evaluate(
    stockCode: str,
    *,
    detail: bool = False,
    basePeriod: str | None = None,
    overrides: dict | None = None,
) -> dict | None:
    """신용등급 산출 메인 진입점.

    Capabilities:
        stockCode 단일 입력으로 Company 객체 생성 후 ``evaluateCompany`` 위임. ``credit()``
        진입점이 stockCode 만으로 호출될 때 본 함수를 거친다.

    Args:
        stockCode: 6 자리 KR 종목코드 또는 EDGAR ticker.
        detail: ``True`` 면 7 축 상세 + 시계열 + narrative.
        basePeriod: 분석 기준 기간 (예 ``"2024"``). None 이면 최신.

    Returns:
        dict | None: ``evaluateCompany`` 결과 그대로.

    Raises:
        없음 - Company 인스턴스화 실패 시 None.

    Example:
        >>> from dartlab.credit.engine import evaluate
        >>> result = evaluate("005930")
        >>> result["grade"]
        'dCR-AA+'

    Guide:
        본 함수는 stockCode → Company 생성만 담당. 모든 로직은 ``evaluateCompany``.

    When:
        ``credit(stockCode)`` 가 본 함수 위임.

    How:
        ``dartlab.company.Company(stockCode)`` → ``evaluateCompany`` 위임.

    Requires:
        - L1 raw: DART/EDGAR 정기보고서 접근 가능

    See Also:
        - ``dartlab.credit.engine.evaluateCompany`` : 본 함수 위임 대상
        - ``dartlab.credit.credit`` : 사용자 진입점

    AIContext:
        AI 가 직접 호출하지 않는다 (``credit(stockCode)`` 권장).
    """
    from dartlab.core.companyAccess import openCompany

    company = openCompany(stockCode)
    return evaluateCompany(company, detail=detail, basePeriod=basePeriod, overrides=overrides)


def evaluateCompany(
    company,
    *,
    detail: bool = False,
    basePeriod: str | None = None,
    overrides: dict | None = None,
) -> dict | None:
    """Company → dCR 신용등급 (3-Track 분기 + CHS·Notch 보정).

    Capabilities:
        Company 의 업종/기업유형으로 Track A/B/C 분기 → 7 (또는 5) 축 가중평균
        → CHS PD 보정 → Notch 7 룰 (재무약화/사업위험/지배구조 등) → dCR 등급
        (AAA ~ D, 20 단계). credit engine 의 단일 진입점.

    Args:
        company: DartCompany 또는 EdgarCompany 인스턴스.
        detail: ``True`` 면 metricsHistory + businessStability + narratives
            포함 (보고서 생성용). ``False`` 면 grade + score 만.
        basePeriod: 분석 기준 기간 (예 ``"2024"``). ``None`` 이면 최신.

    Returns:
        dict | None: 다음 키 (BS/IS/CF 누락 시 ``None``):
            - ``grade`` (str): dCR 등급 (예 ``"dCR-AA+"``)
            - ``gradeRaw`` (str): 등급 코드
            - ``gradeDescription``/``gradeCategory`` (str)
            - ``investmentGrade`` (bool): 투자적격 여부
            - ``score`` (float): 위험 점수 (0~100, 0=최우량)
            - ``healthScore`` (float): 100 - score
            - ``currentScore`` (float): 시계열 안정화 전
            - ``pdEstimate`` (float): 부도확률 (%)
            - ``eCR`` (str|None): 현금흐름등급 (Track B 는 None)
            - ``outlook`` (str): 전망 ("안정적"/"긍정적"/"부정적")
            - ``sector``/``captiveFinance``/``holding`` (str/bool)
            - ``latestPeriod`` (str)
            - ``chsAdjustment``/``notchAdjustment`` (dict|None)
            - ``divergenceExplanation`` (list[str])
            - ``methodologyVersion`` (str)
            - ``axes`` (list[dict]): 비금융 7 축 점수 또는 금융 비채점 회계 프록시 진단
            - ``metricsHistory`` (detail=True): 기간별 시계열
            - ``narratives`` (detail=True): 서사 dict

    Raises:
        없음.

    Example:
        >>> from dartlab.credit.engine import evaluateCompany
        >>> r = evaluateCompany(Company("005930"))
        >>> r["grade"], r["outlook"]
        ('dCR-AA+', '안정적')

    Guide:
        3-Track 분류:
        - Track A (일반): 7 축 (repayment/leverage/liquidity/cashFlow/
          businessStability/reliability/disclosureRisk)
        - Track B (금융): 유형별 규제지표 calibration 전까지 accounting proxy
          ``diagnostic_only``. grade/PD/outlook 비발행
        - Track C (지주): 7 축 + 가중치 차별화 + 별도재무 블렌딩

    When:
        Company 객체 단위 신용 분석이 필요할 때. ``Company.credit`` / ``creditCompany`` 본 함수
        위임.

    How:
        ``_getSectorInfo`` / ``_isFinancial`` 분기. 비금융은 ``calcAllMetrics`` 축별 metric →
        가중평균 → CHS/Notch → 20 단계 grade. 금융은 공통기간 회계 프록시와 coverage gap만 반환.

    See Also:
        - ``credit`` (top-level): stockCode 진입점
        - ``calcAllMetrics``: 축별 metric 산출 (본 함수 호출)
        - ``computeChsProbability``: CHS PD 보정
        - ``_calcNotchAdjustment``: Notch 7 룰

    Requires:
        Company.finance (BS/IS/CF) + 종가 (CHS) + 업종 룩업.

    AIContext:
        ``grade`` + ``outlook`` 만 인용 금지 - divergenceExplanation 과 notch
        / CHS adjustment 도 함께 노출해 등급 변동 근거 투명화. invest
        decision 은 grade + score + 시계열 모두 검토.

    LLM Specifications:
        AntiPatterns:
            - Track B 금융사의 ``grade``/``pdEstimate``/``eCR`` None을 누락 오류로
              해석 금지. 유형별 규제지표 calibration 전 의도적 비발행이다.
            - basePeriod 미지정 시 최신이 partial quarter 인 경우 자동
              skip (R25-1) - currentScore 와 score 차이 발생 가능, 정상.
        OutputSchema:
            상기 22 키 dict. detail=True 시 metricsHistory + narratives 추가.
        Prerequisites:
            Company.finance + sectorThresholds 로드 + 종가 cache (CHS 입력).
        Freshness:
            finance = 최신 분기. CHS = 종가 cache 동기화.
        Dataflow:
            company → _getSectorInfo → Track 분기 → calcAllMetrics →
            가중평균 → calcCHS → notch 7 룰 → mapTo20Grade → dict.
        TargetMarkets: KR (DART) 만. US (EDGAR) 는 KR(WICS) calibration 미검증이라
            등급 미산출(None) - US calibration 은 Slice2 (_usDefaultThresholds).
    """
    # ⛔ 시장 가드 - 등급표·임계값은 KR(WICS 업종·한국 회계) calibration 전용.
    # US(EDGAR) 회사를 그대로 태우면 sectorThresholds 가 sector=None→_defaultThresholds(KR)
    # 를 US-GAAP 숫자에 먹여 non-None *가짜 등급* 을 낸다(확신 오정렬). _revenueSelect 의
    # 정직 None 과 대칭화 - 비-KR 시장은 등급 미산출(None). US calibration = Slice2.
    # KR 하위시장(KOSPI/KOSDAQ/KONEX)·미지정·비-str(mock)은 KR 로 통과 - US/JP 등 외화회계만 차단.
    _market = getattr(company, "market", "KR")
    if isinstance(_market, str) and _market.strip().upper() not in ("", "KR", "KOSPI", "KOSDAQ", "KONEX"):
        return None

    from dartlab.synth.overrides import validateOverrides

    requestedOverrides = validateOverrides(overrides, engine="credit")

    sector, industryGroup = _getSectorInfo(company)
    isFinancialCo = _isFinancial(company)

    if isFinancialCo:
        financialResult = _evaluateFinancial(
            company,
            detail=detail,
            basePeriod=basePeriod,
            sector=sector,
            industryGroup=industryGroup,
        )
        if financialResult is not None and requestedOverrides:
            financialResult["appliedOverrides"] = {}
            financialResult["ignoredOverrides"] = {
                key: "금융회사 Track B에는 일반기업 override calibration이 없습니다." for key in requestedOverrides
            }
        return financialResult

    metrics = calcAllMetrics(company, basePeriod=basePeriod)
    if metrics is None or not metrics.get("history"):
        return None

    _CORE_METRIC_KEYS = ("ebitda", "ocf", "netIncome", "interestExpense")
    history = metrics["history"]
    # 최신 행에 시점 잔액만 있으면 손익 또는 현금흐름이 관측된 최근 행으로 평가한다.
    observed = (row for row in history if any(row.get(k) is not None for k in _CORE_METRIC_KEYS))
    latest = dict(next(observed, history[0]))
    applied, ignored, adjustments = _applyCreditOverrides(latest, requestedOverrides)
    card = _scoreCompany(company, latest, metrics, sector, industryGroup)
    result = _assessCredit(company, latest, metrics, card, basePeriod)
    if requestedOverrides:
        result.update(
            appliedOverrides=applied,
            ignoredOverrides=ignored,
            scenarioMetrics=latest,
            scenarioAdjustments=adjustments,
        )
    if detail:
        _attachCreditDetail(result, metrics, card)
    return result


class _Scorecard(NamedTuple):
    """비금융사 채점과 조정·보고 단계가 공유하는 동일한 평가 기준."""

    axes: list[dict]
    thresholds: dict
    sectorLabel: str
    captive: bool
    holding: bool
    separate: dict | None


def _creditThresholds(sector, industryGroup, captive: bool, holding: bool) -> tuple[dict, str]:
    """캡티브 금융을 우선하고 지주사·일반기업에 해당 기준표를 적용한다."""
    if captive:
        from dartlab.credit.features.sectorThresholds import _airlineThresholds

        return _airlineThresholds(), f"{getSectorLabel(sector)} (캡티브금융조정)"
    if holding:
        from dartlab.credit.features.sectorThresholds import _holdingThresholds

        return _holdingThresholds(), f"{getSectorLabel(sector)} (지주사조정)"
    return getThresholds(sector, industryGroup), getSectorLabel(sector)


def _scoreEntry(name: str, value: float | None, threshold: dict) -> dict:
    return {"name": name, "value": value, "score": scoreMetric(value, threshold)}


def _axisMetrics(latest: dict, metrics: dict, thresholds: dict) -> list[tuple[str, list]]:
    """관측된 지표와 원래 순서를 보존해 일곱 축을 구성한다."""
    focf = latest.get("focfToDebt")
    if (latest.get("fcf") or 0) < 0:
        focfEntry = {"name": "FOCF/Debt", "value": focf, "score": None}
    else:
        focfEntry = _scoreEntry("FOCF/Debt", focf, thresholds["focf_to_debt"])

    repayment = [
        _scoreEntry("FFO/총차입금", latest.get("ffoToDebt"), thresholds["ffo_to_debt"]),
        _scoreEntry("Debt/EBITDA", latest.get("debtToEbitda"), thresholds["debt_to_ebitda"]),
        focfEntry,
        _scoreEntry("EBITDA/이자비용", latest.get("ebitdaInterestCoverage"), thresholds["ebitda_interest_coverage"]),
    ]
    leverage = [
        _scoreEntry("부채비율", latest.get("debtRatio"), thresholds["debt_ratio"]),
        _scoreEntry("차입금의존도", latest.get("borrowingDependency"), thresholds["borrowing_dependency"]),
        _scoreEntry("순차입금/EBITDA", latest.get("netDebtToEbitda"), thresholds["net_debt_to_ebitda"]),
    ]
    liquidity = [
        _scoreEntry("유동비율", latest.get("currentRatio"), thresholds["current_ratio"]),
        _scoreEntry("현금비율", latest.get("cashRatio"), thresholds["cash_ratio"]),
        _scoreEntry("단기차입금비중", latest.get("shortTermDebtRatio"), thresholds["short_term_debt_ratio"]),
    ]
    return [
        ("채무상환능력", repayment),
        ("자본구조", leverage),
        ("유동성", liquidity),
        ("현금흐름", _scoreCashFlow(latest, metrics)),
        ("사업안정성", _scoreBusinessStability(metrics.get("businessStability", {}))),
        ("재무신뢰성", _scoreReliability(metrics.get("reliability", {}), metrics.get("auditOpinion"))),
        ("공시리스크", _scoreDisclosureRisk(metrics.get("disclosureRisk"))),
    ]


def _blendSeparateScores(scores: list[float | None], separate: dict, thresholds: dict) -> None:
    """지주사와 캡티브 금융의 세 축에만 별도재무제표를 반영한다."""
    repayment = [_scoreEntry("별도D/EBITDA", separate.get("separateDebtToEbitda"), thresholds["debt_to_ebitda"])]
    leverage = [
        _scoreEntry("별도부채비율", separate.get("separateDebtRatio"), thresholds["debt_ratio"]),
        _scoreEntry("별도차입금의존도", separate.get("separateBorrowingDep"), thresholds["borrowing_dependency"]),
    ]
    scores[0] = _blendOFS(scores[0], axisScore(repayment))
    scores[1] = _blendOFS(scores[1], axisScore(leverage))
    cashFlow = scores[3]
    if cashFlow is None:
        return
    separateCash = [
        scoreMetric(
            separate.get("separateOcfToSales"), thresholds.get("ocf_to_sales", thresholds.get("cash_ratio", {}))
        ),
        scoreMetric(separate.get("separateOcfToDebt"), thresholds.get("focf_to_debt", {})),
    ]
    observed = [score for score in separateCash if score is not None]
    if observed:
        scores[3] = round(cashFlow * 0.5 + (sum(observed) / len(observed)) * 0.5, 2)


def _scoreCompany(company, latest: dict, metrics: dict, sector, industryGroup) -> _Scorecard:
    """기업 유형에 따라 기준표, 별도 조정과 가중치를 확정한다."""
    holding = _isHolding(company)
    borrowing = latest.get("totalBorrowing") or 0
    captive = _isCaptiveFinance(borrowing, latest.get("ebitda"), False) or _isCaptiveByOFS(company, borrowing)
    cyclical = _isCyclical(sector)
    thresholds, label = _creditThresholds(sector, industryGroup, captive, holding)
    groups = _axisMetrics(latest, metrics, thresholds)
    scores = [axisScore(items) for _, items in groups]

    separate = None
    if (holding or captive) and scores[0] is not None:
        from dartlab.credit.scoring.metrics import calcSeparateMetrics

        separate = calcSeparateMetrics(company)
        if separate is not None:
            _blendSeparateScores(scores, separate, thresholds)

    threshold = _CONFIG["axis1_compress_threshold"]
    repayment = scores[0]
    if (captive or holding or cyclical) and repayment is not None and repayment > threshold:
        scores[0] = round(threshold + (repayment - threshold) * _CONFIG["axis1_compress_ratio"], 2)

    weights = _WEIGHTS["captive" if captive or cyclical else "holding" if holding else "default"]
    axes = [
        {
            "name": name,
            "score": score,
            "weight": weight,
            "metrics": items,
            "contribution": round(score * weight, 2) if score is not None else None,
        }
        for (name, items), score, weight in zip(groups, scores, weights, strict=True)
    ]
    return _Scorecard(axes, thresholds, label, captive, holding, separate)


def _creditCoverage(axes: list[dict]) -> dict:
    """네 핵심 축과 최소 여덟 지표가 실제 관측됐는지 검사한다."""
    observed = [axis for axis in axes if axis["score"] is not None]
    core = axes[:4]
    observedCore = sum(axis["score"] is not None for axis in core)
    observedMetrics = sum(
        1
        for axis in core
        for metric in axis["metrics"]
        if (metric.get("score") if isinstance(metric, dict) else metric[1]) is not None
    )
    return {
        "observedAxes": len(observed),
        "totalAxes": len(axes),
        "observedCoreAxes": observedCore,
        "requiredCoreAxes": 4,
        "observedCoreMetrics": observedMetrics,
        "minimumCoreMetrics": 8,
        "expectedCoreMetrics": sum(len(axis["metrics"]) for axis in core),
        "observedWeightPct": round(sum(axis["weight"] for axis in observed) * 100, 1),
        "gradeEligible": observedCore == 4 and observedMetrics >= 8,
    }


def _withheldGrade(coverage: dict, score: float | None, basePeriod: str | None) -> dict:
    """비교 기준이 부족하거나 과거 평가일인 경우 등급과 부도확률의 발행을 보류한다."""
    if not coverage["gradeEligible"]:
        reason = (
            "일반기업 dCR 발행에 필요한 핵심 4축과 최소 8개 핵심 지표가 "
            f"충족되지 않았습니다 (핵심축 {coverage['observedCoreAxes']}/4, "
            f"핵심지표 {coverage['observedCoreMetrics']}/{coverage['expectedCoreMetrics']})."
        )
    elif score is None:
        reason = "관측된 축의 유효 가중치가 없어 신용점수를 산출할 수 없습니다."
        coverage["gradeEligible"] = False
    else:
        reason = (
            "과거 재무기간에 대응하는 공시 가용일·시장가격·변동성·규모 notch의 "
            "point-in-time 입력이 고정되지 않아 dCR 등급과 PD를 발행할 수 없습니다."
        )
    diagnostic = score is not None and basePeriod is not None
    result = {
        "assessmentStatus": "diagnostic_only" if diagnostic else "blocked",
        "blockedReason": reason,
        "grade": None,
        "gradeRaw": None,
        "gradeDescription": "과거등급 미산출" if diagnostic else "자료부족",
        "gradeCategory": None,
        "investmentGrade": None,
        "score": None,
        "healthScore": None,
        "currentScore": None,
        "pdEstimate": None,
        "eCR": None,
        "outlook": "N/A",
        "chsAdjustment": None,
        "notchAdjustment": None,
        "divergenceExplanation": None,
    }
    if diagnostic:
        result.update(basePeriod=basePeriod, pointInTime=False, diagnosticFinancialScore=score)
    return result


def _issueGrade(company, latest: dict, metrics: dict, card: _Scorecard, currentScore: float) -> dict:
    """발행 가능한 현재 점수에만 시계열, CHS와 notch 조정을 적용한다."""
    historicalScores = _calcHistoricalScores(metrics, card.thresholds)
    overall = _applyTimeSeriesSmoothing(currentScore, historicalScores)
    grade, gradeDesc, pdEstimate, overall, chsResult, notchAdj, divExpl = _applyPostAdjustments(
        company, overall, latest, metrics, card.axes, card.captive, card.holding, card.separate
    )
    history = metrics["history"]
    cashTrend = all(row.get("ocf") is not None and row["ocf"] > 0 for row in history[:3]) if len(history) >= 3 else None
    return {
        "assessmentStatus": "usable",
        "blockedReason": None,
        "grade": f"dCR-{grade}",
        "gradeRaw": grade,
        "gradeDescription": gradeDesc,
        "gradeCategory": gradeCategory(grade),
        "investmentGrade": isInvestmentGrade(grade),
        "score": overall,
        "healthScore": round(100 - overall, 2),
        "currentScore": currentScore,
        "pdEstimate": pdEstimate,
        "eCR": cashFlowGrade(
            latest.get("ocfToSales"), (latest.get("fcf") or 0) > 0, latest.get("ocfToDebt"), cashTrend
        ),
        "outlook": creditOutlook([currentScore, *historicalScores]),
        "chsAdjustment": chsResult,
        "notchAdjustment": notchAdj if notchAdj["totalNotch"] != 0 else None,
        "divergenceExplanation": divExpl,
    }


def _assessCredit(company, latest: dict, metrics: dict, card: _Scorecard, basePeriod: str | None) -> dict:
    """관측 범위와 점수의 유효성을 확인하고 세 가지 판정에 공통 근거를 포함한다."""
    coverage = _creditCoverage(card.axes)
    currentScore = weightedScore(card.axes) if coverage["gradeEligible"] else None
    if currentScore is None or basePeriod is not None:
        result = _withheldGrade(coverage, currentScore, basePeriod)
    else:
        result = _issueGrade(company, latest, metrics, card, currentScore)
    result.update(
        coverage=coverage,
        sector=card.sectorLabel,
        captiveFinance=card.captive,
        holding=card.holding,
        latestPeriod=latest.get("period"),
        methodologyVersion="v4.0",
        _scoreMeaning=_CREDIT_SCORE_LEGEND,
        axes=[
            {
                "name": axis["name"],
                "score": axis["score"],
                "weight": round(axis["weight"] * 100),
                "contribution": axis["contribution"],
                "metrics": _normalizeMetricsForOutput(axis["metrics"]),
            }
            for axis in card.axes
        ],
    )
    return result


def _attachCreditDetail(result: dict, metrics: dict, card: _Scorecard) -> None:
    """모든 진단에 관측 자료를 제공하고 발행한 등급에만 해설을 추가한다."""
    result["metricsHistory"] = metrics["history"]
    for key in ("businessStability", "reliability", "disclosureRisk", "auditOpinion", "auditOpinionEvidence"):
        result[key] = metrics.get(key)
    if result["assessmentStatus"] != "usable":
        return
    for key in ("borrowingsDetail", "provisionsDetail", "profile", "segmentComposition", "rank"):
        result[key] = metrics.get(key)
    result["separateMetrics"] = card.separate

    from dartlab.credit.features.narrative import (
        buildNarratives,
        buildOverallNarrative,
        narrateBorrowings,
        narrateCausalChain,
        narrateProfile,
        narrateTrend,
    )

    history = metrics["history"]
    narratives = buildNarratives(result, captive=card.captive, holding=card.holding, separateMetrics=card.separate)
    result["narratives"] = {
        "overall": buildOverallNarrative(
            result, narratives, captive=card.captive, holding=card.holding, separateMetrics=card.separate
        ),
        "causalChain": narrateCausalChain(history[0], result),
        "profile": narrateProfile(metrics.get("profile"), metrics.get("segmentComposition"), metrics.get("rank")),
        "trend": narrateTrend(history),
        "borrowings": narrateBorrowings(metrics.get("borrowingsDetail"), history[0]),
        "axes": [
            {"axis": n.axisName, "summary": n.summary, "details": n.details, "severity": n.severity} for n in narratives
        ],
    }


def _applyCreditOverrides(
    latest: dict,
    requested: dict,
) -> tuple[dict, dict[str, str], dict[str, dict[str, float]]]:
    """검증된 신용 override를 실제 점수 입력에 적용한다.

    명시 override는 stress preset 뒤에 적용한다. 계산에 쓰이지 않는 키는
    적용된 것처럼 기록하지 않고 ``ignoredOverrides``에 이유를 남긴다.
    """
    if not requested:
        return {}, {}, {}

    applied: dict = {}
    ignored: dict[str, str] = {}
    adjustments: dict[str, dict[str, float]] = {}

    stress = requested.get("scenarioStress")
    stressFactors = {
        "mild": {
            "debtRatio": 1.10,
            "ebitdaInterestCoverage": 0.85,
            "currentRatio": 0.90,
            "ocfToDebt": 0.85,
            "focfToDebt": 0.80,
        },
        "moderate": {
            "debtRatio": 1.25,
            "ebitdaInterestCoverage": 0.65,
            "currentRatio": 0.75,
            "ocfToDebt": 0.65,
            "focfToDebt": 0.50,
        },
        "severe": {
            "debtRatio": 1.50,
            "ebitdaInterestCoverage": 0.40,
            "currentRatio": 0.55,
            "ocfToDebt": 0.35,
            "focfToDebt": 0.20,
        },
    }
    if stress is not None:
        factors = stressFactors.get(stress) if isinstance(stress, str) else None
        if factors is None:
            ignored["scenarioStress"] = "mild, moderate, severe 중 하나여야 합니다."
        else:
            for metric, factor in factors.items():
                before = latest.get(metric)
                if isinstance(before, bool) or not isinstance(before, (int, float)):
                    continue
                after = round(float(before) * factor, 6)
                latest[metric] = after
                adjustments[metric] = {"before": float(before), "after": after}
            if adjustments:
                applied["scenarioStress"] = stress
            else:
                ignored["scenarioStress"] = "stress를 적용할 관측 지표가 없습니다."

    keyMap = {
        "debtRatio": "debtRatio",
        "interestCoverage": "ebitdaInterestCoverage",
        "currentRatio": "currentRatio",
        "ocfToDebt": "ocfToDebt",
        "fcfToDebt": "focfToDebt",
    }
    for publicKey, metricKey in keyMap.items():
        if publicKey not in requested:
            continue
        value = requested[publicKey]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            ignored[publicKey] = "숫자 값이어야 합니다."
            continue
        before = latest.get(metricKey)
        latest[metricKey] = float(value)
        applied[publicKey] = value
        if isinstance(before, (int, float)) and not isinstance(before, bool):
            adjustments[metricKey] = {"before": float(before), "after": float(value)}

    if "quickRatio" in requested:
        ignored["quickRatio"] = "현재 dCR 유동성 축에는 검증된 당좌비율 calibration이 없습니다."

    return applied, ignored, adjustments
