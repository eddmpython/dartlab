"""통합 분석 파이프라인."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from dartlab.analysis.financial.companyContext import getRatios
from dartlab.analysis.financial.insight._gradingGovernance import _companyReport, _reportResult
from dartlab.analysis.financial.insight.anomaly import detectAuditRedFlags, runAnomalyDetection
from dartlab.analysis.financial.insight.detector import detectFinancialSector
from dartlab.analysis.financial.insight.distress import calcDistress
from dartlab.analysis.financial.insight.grading import (
    analyzeCashflow,
    analyzeCoreEarnings,
    analyzeGovernance,
    analyzeHealth,
    analyzeOpportunitySummary,
    analyzePerformance,
    analyzePredictability,
    analyzeProfitability,
    analyzeRiskSummary,
    analyzeUncertainty,
    disclosureGapFlags,
)
from dartlab.analysis.financial.insight.summary import classifyProfile, generateSummary
from dartlab.analysis.financial.insight.types import AnalysisResult, Anomaly, AuditDataForAnomaly, MarketDataForDistress
from dartlab.analysis.financial.ratios import calcRatios
from dartlab.frame.sector import Sector

if TYPE_CHECKING:
    from dartlab.core.protocols import CompanyProtocol as Company

FinancialSeries = dict[str, dict[str, list[float | None]]]
SeriesPair = tuple[FinancialSeries, list[str]]


def _auditOpinionDetails(auditResult, auditors, opinions, kamCounts):
    hasGoingConcern = False
    # docs 기반: opinionDf (KAM, goingConcern 포함)
    opDf = getattr(auditResult, "opinionDf", None)
    if opDf is not None and len(opDf) > 0:
        # KAM 건수 추출
        if "keyAuditMatters" in opDf.columns:
            for row in opDf.iter_rows(named=True):
                kam = row.get("keyAuditMatters")
                if kam and isinstance(kam, str) and len(kam.strip()) > 0:
                    kamCounts.append(kam.count(",") + 1)
                else:
                    kamCounts.append(0)

        # goingConcern 확인 (최신기)
        if "goingConcern" in opDf.columns:
            latestGc = opDf.row(-1, named=True).get("goingConcern")
            if latestGc and isinstance(latestGc, str) and len(latestGc.strip()) > 0:
                hasGoingConcern = True

        # opinionDf에서 auditors/opinions 보강 (Report API 없을 때)
        if not auditors and "auditor" in opDf.columns:
            auditors = opDf["auditor"].to_list()
        if not opinions and "opinion" in opDf.columns:
            opinions = opDf["opinion"].to_list()
    return auditors, opinions, hasGoingConcern


def _extractAuditData(company: Company | None) -> AuditDataForAnomaly | None:
    """Company에서 감사 데이터를 추출하여 AuditDataForAnomaly DTO 생성."""
    if company is None:
        return None

    rpt = _companyReport(company)
    if rpt is None:
        return None

    auditors: list[str | None] = []
    opinions: list[str | None] = []
    fees: list[float | None] = []
    kamCounts: list[int | None] = []
    hasGoingConcern = False
    hasInternalControlWeakness = False

    # docs 파이프라인 감사 데이터 (opinionDf, feeDf)
    try:
        auditResult = _reportResult(rpt, "audit")
        if auditResult is not None:
            # Report API 기반: auditors, opinions 시계열
            rawAuditors = getattr(auditResult, "auditors", None)
            rawOpinions = getattr(auditResult, "opinions", None)
            if rawAuditors:
                auditors = list(rawAuditors)
            if rawOpinions:
                opinions = list(rawOpinions)

            auditors, opinions, hasGoingConcern = _auditOpinionDetails(auditResult, auditors, opinions, kamCounts)
            # feeDf에서 보수 추출
            feeDf = getattr(auditResult, "feeDf", None)
            if feeDf is not None and len(feeDf) > 0:
                feeCol = (
                    "actualFee"
                    if "actualFee" in feeDf.columns
                    else "contractFee"
                    if "contractFee" in feeDf.columns
                    else None
                )
                if feeCol:
                    fees = feeDf[feeCol].to_list()
    except (AttributeError, TypeError):
        pass

    # 내부통제 취약점
    try:
        ic = getattr(rpt, "internalControl", None)
        if ic is not None:
            controlDf = getattr(ic, "controlDf", None)
            if controlDf is not None and len(controlDf) > 0:
                latestRow = controlDf.row(-1, named=True)
                if latestRow.get("hasWeakness"):
                    hasInternalControlWeakness = True
    except (AttributeError, IndexError):
        pass

    # 데이터가 하나도 없으면 None
    if (
        not auditors
        and not opinions
        and not fees
        and not kamCounts
        and not hasGoingConcern
        and not hasInternalControlWeakness
    ):
        return None

    return AuditDataForAnomaly(
        auditors=auditors,
        opinions=opinions,
        fees=fees,
        kamCounts=kamCounts,
        hasGoingConcern=hasGoingConcern,
        hasInternalControlWeakness=hasInternalControlWeakness,
    )


def _ratioArchetypeOverride(company: Company | None) -> str | None:
    """업종별 비율 아키타입 강제 지정 (금융업 등 특수 업종)."""
    if company is None:
        return None

    try:
        from dartlab.frame.sector import IndustryGroup
    except ImportError:
        return None

    sectorInfo = getattr(company, "sector", None)
    industryGroup = getattr(sectorInfo, "industryGroup", None)
    if not isinstance(industryGroup, IndustryGroup):
        return None
    mapping = {
        IndustryGroup.BANK: "bank",
        IndustryGroup.INSURANCE: "insurance",
        IndustryGroup.DIVERSIFIED_FINANCIALS: "securities",
    }
    return mapping.get(industryGroup)


def _validatedSeriesPair(value: object, *, source: str) -> SeriesPair | None:
    """Provider builder 반환값을 analysis 입력 계약으로 검증한다."""
    if value is None:
        return None
    if not isinstance(value, tuple) or len(value) != 2:
        raise TypeError(f"{source} must return (series, periods) or None")
    series, periods = value
    if not isinstance(series, dict) or not isinstance(periods, list) or not all(isinstance(p, str) for p in periods):
        raise TypeError(f"{source} returned an invalid finance series pair")
    return cast(SeriesPair, value)


def _seriesPairsFromCompany(company) -> tuple[SeriesPair | None, SeriesPair | None]:
    """Company에서 분기·연간 시계열 짝을 얻는다.

    DART와 EDGAR Company가 가진 내부 series builder를 호출자 adapter 한 곳에서
    해소한다. builder 실행 오류는 데이터 부재로 바꾸지 않고 그대로 전달한다.
    """
    build = getattr(company, "_getFinanceBuild", None)
    if callable(build):
        return (
            _validatedSeriesPair(build("q"), source="_getFinanceBuild('q')"),
            _validatedSeriesPair(build("y"), source="_getFinanceBuild('y')"),
        )

    build = getattr(company, "_buildFinanceSeries", None)
    if callable(build):
        return (
            _validatedSeriesPair(build(freq="Q"), source="_buildFinanceSeries(freq='Q')"),
            _validatedSeriesPair(build(freq="Y"), source="_buildFinanceSeries(freq='Y')"),
        )

    return None, None


def _marketDistress(isFinancial, marketData, ratios):
    mertonDict: dict | None = None
    if not isFinancial and marketData is not None:
        try:
            from dartlab.synth.distress.merton import calcEquityVolatility, solveMerton

            vol = calcEquityVolatility(marketData.dailyReturns)
            if vol > 0:
                mertonResult = solveMerton(
                    equityValue=marketData.marketCap,
                    debtFaceValue=ratios.totalLiabilities or 0,
                    equityVolatility=vol,
                    riskFreeRate=marketData.riskFreeRate,
                )
                if mertonResult is not None:
                    mertonDict = {
                        "d2d": mertonResult.d2d,
                        "pd": mertonResult.pd,
                        "converged": mertonResult.converged,
                    }
        except ImportError:
            pass  # scipy 미설치 → Merton 축 제외, 4축으로 동작
    return mertonDict


def analyzeFinancial(
    stockCode: str,
    company: Company | None = None,
    *,
    corpName: str | None = None,
    qSeriesPair: SeriesPair | None = None,
    aSeriesPair: SeriesPair | None = None,
    marketData: MarketDataForDistress | None = None,
    currency: str | None = None,
) -> AnalysisResult | None:
    """종목 종합 인사이트 분석.

    Capabilities:
        - 재무비율 + 10 영역 InsightResult + 11 anomaly 룰 + distress (4~5 모델) +
          summary 텍스트 + profile (성장/안정/배당 등) 통합 결과 생성.

    Args:
        stockCode: 종목코드 또는 CIK.
        company: Company 인스턴스. None이고 series도 없으면 DART pivot 시도.
        corpName: 회사명. company가 없을 때 사용.
        qSeriesPair: (qSeries, qPeriods). None이면 DART pivot에서 빌드.
        aSeriesPair: (aSeries, aYears). None이면 DART pivot에서 빌드.
        marketData: 시장 기반 부실 분석 입력. None이면 4축, 제공 시 Merton 5축.
        currency: 통화 코드. None이면 company에서 자동 추출 (기본 KRW).

    Returns:
        AnalysisResult 또는 데이터 부족 시 None.

    Guide:
        insight 엔진 단일 진입점. UI 카드 / 대화형 답변 모두 본 함수 결과 직접 사용.

    When:
        Ask Workbench 의 ‘재무 분석’ 의도. Company 객체 또는 stockCode 만 있을 때.

    How:
        FinanceDocAccessor 로 series → 회사의 최신 재무비율(RatioResult) → detectFinancialSector → 10 영역 분석
        → anomaly → distress → summary 순.

    Requires:
        FinanceDocAccessor (DART/EDGAR pivot 캐시). marketData 는 옵션.

    Raises:
        Company의 finance builder가 낸 오류를 그대로 전달한다.

    Example:
        >>> analyzeFinancial("005930")
        AnalysisResult(corpName='삼성전자', ...)

    See Also:
        - analyzeAudit: 감사 단독 분석
        - calcDistress: 부실 종합 모델

    AIContext:
        AnalysisResult.summary 가 사용자 친화 텍스트. profile + distress.zone + risk.grade 3
        조합으로 대표 답변 구성.
    """
    # 두 계열은 호출부가 넘기거나 company 에서 얻는다. 예전에는 DI accessor 로 만드는 길이
    # 있었는데 그 accessor 는 등록 대상이 비어 영원히 None 이었고, 그 길을 걷어낸 뒤로는
    # 아무도 계열을 안 넘겨서 이 함수가 어디서도 결과를 못 냈다. 레포 전체에 `SeriesPair` 를
    # 만드는 자리가 하나도 없었다. 그래서 scorecard 등급도 예측 확률 보정도 조용히 죽어 있었다.
    if (qSeriesPair is None or aSeriesPair is None) and company is not None:
        fromCompany = _seriesPairsFromCompany(company)
        qSeriesPair = qSeriesPair or fromCompany[0]
        aSeriesPair = aSeriesPair or fromCompany[1]
    if qSeriesPair is None or aSeriesPair is None:
        return None

    qSeries, qPeriods = qSeriesPair
    aSeries, aYears = aSeriesPair

    # currency 자동 추출: company에서 가져오거나 기본 KRW
    if currency is None:
        companyCurrency = getattr(company, "currency", None)
        currency = companyCurrency if isinstance(companyCurrency, str) and companyCurrency else "KRW"
    market = "US" if currency == "USD" else "KR"

    ratios = getRatios(company) or calcRatios(
        aSeries,
        annual=True,
        archetypeOverride=_ratioArchetypeOverride(company),
        currency=currency,
    )

    if company is None and corpName is None:
        # F5: company 직접 import 제거 → FinanceDataAccessor.lookupCompany (정공법 B)
        try:
            from dartlab.core.di import getFinanceAccessor

            company = getFinanceAccessor().lookupCompany(stockCode)
        except (ValueError, AttributeError, RuntimeError):
            pass

    isFinancial, _ = detectFinancialSector(aSeries, ratios)

    sector = Sector.UNKNOWN
    if company is not None:
        sectorInfo = getattr(company, "sector", None)
        sector = sectorInfo.sector if sectorInfo else Sector.UNKNOWN

    insights = {}
    insights["performance"] = analyzePerformance(aSeries, aYears, qSeries, qPeriods, isFinancial)
    insights["profitability"] = analyzeProfitability(ratios, aSeries, isFinancial, sector=sector, market=market)
    insights["health"] = analyzeHealth(ratios, isFinancial, currency=currency)
    insights["cashflow"] = analyzeCashflow(ratios, aSeries, isFinancial)
    insights["governance"] = analyzeGovernance(company) if company else analyzeGovernance(None)
    insights["predictability"] = analyzePredictability(aSeries, aYears, isFinancial)
    insights["uncertainty"] = analyzeUncertainty(aSeries, aYears, isFinancial)
    insights["coreEarnings"] = analyzeCoreEarnings(aSeries, aYears, isFinancial)
    insights["risk"] = analyzeRiskSummary(insights)

    # diff + 재무 교차 Red Flag (공시 텍스트 변화 vs 재무 지표 불일치)
    healthGrade = insights.get("health")
    healthGradeStr = healthGrade.grade if healthGrade else None
    gapFlags = disclosureGapFlags(company, healthGrade=healthGradeStr)
    if gapFlags and insights["risk"] is not None:
        insights["risk"].risks.extend(gapFlags)
        insights["risk"].details.extend(f.text for f in gapFlags)

    insights["opportunity"] = analyzeOpportunitySummary(insights)

    # 감사 데이터 추출 (Company가 있을 때만)
    auditData = _extractAuditData(company) if company is not None else None
    anomalies = runAnomalyDetection(aSeries, isFinancial, auditData=auditData)

    # Merton 시장 기반 모델 (비금융 + marketData 제공 시).
    # credit 의 MertonResult dataclass → dict 로 변환해 distress 에 전달.
    # distress 는 도메인 결과 dataclass 직접 import 안 함 (옵션 C 사상).
    mertonDict = _marketDistress(isFinancial, marketData, ratios)

    distress = calcDistress(ratios, anomalies, isFinancial, mertonResult=mertonDict)

    resolvedName = corpName or (company.corpName if company else stockCode)
    grades = {k: v.grade for k, v in insights.items()}
    profile = classifyProfile(grades)
    summaryText = generateSummary(resolvedName, insights, anomalies, profile)

    return AnalysisResult(
        corpName=resolvedName,
        stockCode=stockCode,
        isFinancial=isFinancial,
        performance=insights["performance"],
        profitability=insights["profitability"],
        health=insights["health"],
        cashflow=insights["cashflow"],
        governance=insights["governance"],
        risk=insights["risk"],
        opportunity=insights["opportunity"],
        predictability=insights.get("predictability"),
        uncertainty=insights.get("uncertainty"),
        coreEarnings=insights.get("coreEarnings"),
        anomalies=anomalies,
        distress=distress,
        summary=summaryText,
        profile=profile,
    )


def analyzeAudit(company) -> list[Anomaly]:
    """감사 Red Flag만 단독 분석.

    Parameters
    ----------
    company : Company
        분석 대상 기업.

    Returns
    -------
    list[Anomaly]
        감사 관련 이상 신호 목록.

    Requires:
        company.fetchAuditOpinion / auditor / fee 데이터 보유.

    Raises:
        없음.

    Example:
        >>> analyzeAudit(Company("005930"))
        [Anomaly('warning', 'audit', '...'), ...]
    """
    auditData = _extractAuditData(company)
    return detectAuditRedFlags(auditData)
