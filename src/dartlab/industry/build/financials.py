"""재무 데이터 join: 사업보고서의 연간 금액을 nodes와 산업 집계에 연결한다.

계정과 기간은 재무 스캔과 같은 정본(``scan.io.accounts``)을 사용한다. 외화로 공시하는 회사는 원화 금액과 더할 수 없어
제외한다.
"""

from __future__ import annotations

import logging
from functools import lru_cache

import polars as pl

from dartlab.industry.types import IndustryNode
from dartlab.scan.io.accounts import (
    NI_IDS,
    NI_NMS,
    OP_IDS,
    OP_NMS,
    REVENUE_IDS,
    REVENUE_NMS,
    TA_IDS,
    TA_NMS,
    annualAccountValues,
    coveredPeriods,
)
from dartlab.scan.io.parquet import _ensureScanData, financeAccountRows, financeScanPath

logger = logging.getLogger(__name__)

_ACCOUNTS = {
    "revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"}),
    "opIncome": (OP_IDS, OP_NMS, {"IS", "CIS"}),
    "netIncome": (NI_IDS, NI_NMS, {"IS", "CIS"}),
    "totalAssets": (TA_IDS, TA_NMS, {"BS"}),
}


@lru_cache(maxsize=1)
def _annualTable(_stamp: float | None) -> pl.DataFrame:
    """전종목의 사업연도별 연간 금액(원). 재무 파일이 갱신되면 다시 계산한다."""
    annual = annualAccountValues(financeAccountRows(_ACCOUNTS), _ACCOUNTS).filter(pl.col("currency") == "KRW")
    return annual.with_columns(pl.col("year").cast(pl.Utf8)).drop("currency")


def _annual() -> pl.DataFrame:
    path = financeScanPath(_ensureScanData())
    return _annualTable(path.stat().st_mtime if path.exists() else None)


def _extractYearly(year: str) -> pl.DataFrame:
    """특정 사업연도의 전종목 재무 데이터를 추출.

    Returns
    -------
    pl.DataFrame
        columns: stockCode, revenue, opIncome, netIncome, totalAssets
    """
    return _annual().filter(pl.col("year") == year).drop("year")


def _availableAnnualYears(*, limit: int) -> list[str]:
    """대부분의 회사가 사업보고서를 공시한 사업연도를 최신순으로 반환한다."""
    return coveredPeriods(_annual().drop_nulls("totalAssets")["year"], limit)[::-1]


def attachFinancials(
    nodes: list[IndustryNode],
    *,
    years: list[str] | None = None,
) -> list[IndustryNode]:
    """nodes에 재무 데이터를 붙인다.

    Capabilities:
        IndustryNode 리스트에 ``revenue`` 필드를 in-place 로 채워 반환. 최신 연도부터 fallback —
        연결재무제표 매출액이 있는 가장 최근 연도가 채워짐. 누락 데이터는 None 유지.

    최신 연도부터 시도하여 데이터가 있는 연도를 사용한다.

    Parameters
    ----------
    nodes : list[IndustryNode]
        기존 노드 리스트.
    years : list[str] | None
        시도할 연도 목록 (내림차순). None이면 실제 관측 최신 3개 연도.

    Returns
    -------
    list[IndustryNode]
        revenue 필드가 채워진 노드 리스트.

    Raises:
        없음 — finance.parquet 없거나 빈 결과면 nodes 그대로 반환.

    Example:
        >>> from dartlab.industry.build.financials import attachFinancials
        >>> from dartlab.industry.build.pipeline import loadNodes
        >>> nodes = attachFinancials(loadNodes())
        >>> nodes[0].revenue
        300870000000000

    Guide:
        ``Industry().build()`` 의 stage 후처리 단계에서 호출. ``buildIndustrySummary`` 가
        revenue 값을 산업/공정 집계에 사용.

    When:
        manifest 빌드 (`buildIndustryMap`) 의 재무 attach 단계. 일반 분석 흐름에서는 직접 호출
        않음.

    How:
        ``_extractYearly`` 로 최신 연도부터 finance.parquet 추출 → 종목 → revenue dict → nodes
        in-place 갱신.

    Requires:
        - L1.5 scan: finance.parquet
        - L1 raw: DART 연간 보고서 1 개 이상

    See Also:
        - ``dartlab.industry.build.financials.buildIndustrySummary`` : revenue 소비처
        - ``dartlab.industry.build.financials.buildTimelineSummary`` : 연도별 집계

    AIContext:
        AI 가 직접 호출하지 않는다 (배치). ``Industry().build()`` 후 결과 nodes 의 revenue 필드만
        cite.
    """
    if years is None:
        years = _availableAnnualYears(limit=3)

    # 최신 연도부터 merge

    allFin: dict[str, dict] = {}
    for year in years:
        fin = _extractYearly(year)
        if fin.height == 0:
            continue
        for row in fin.iter_rows(named=True):
            code = row["stockCode"]
            if code not in allFin:  # 최신 연도 우선
                allFin[code] = {**row, "revenuePeriod": year}

    if not allFin:
        return nodes

    finMap = allFin

    for node in nodes:
        data = finMap.get(node.stockCode)
        if data:
            node.revenue = data.get("revenue")
            node.revenuePeriod = data.get("revenuePeriod")

    joinedPeriods = sorted({str(row.get("revenuePeriod")) for row in finMap.values()}, reverse=True)
    logger.info("재무 데이터 %d사 join (periods=%s)", len(finMap), ",".join(joinedPeriods))
    return nodes


def buildIndustrySummary(
    nodes: list[IndustryNode],
    industryId: str,
    *,
    year: str | None = None,
) -> pl.DataFrame:
    """산업별/공정별 재무 집계.

    Capabilities:
        nodes 리스트에서 ``industryId`` 매칭 회사들의 단일 연도 재무를 추출해 stage (공정) 별로
        매출(조)/영업이익(조)/기업수 집계 DataFrame 반환. 산업 카드 헤더 요약의 데이터 소스.

    Parameters
    ----------
    nodes : list[IndustryNode]
        IndustryNode 리스트 (stage 필드 채워진 상태).
    industryId : str
        대상 산업 ID.
    year : str | None
        집계 연도 (예: "2024"). None이면 finance.parquet의 최근 연간 사업연도.

    Returns
    -------
    pl.DataFrame
        columns: stage, 공정명, 매출(조), 영업이익(조), 기업수, 영업이익률(%), coverageRatio

        - ``영업이익률(%)``: stage 단위 **revenue-weighted** 마진 = Σ영업이익 / Σ매출 × 100
          (revenue·opIncome 둘 다 present 인 회사만 집계, 단순평균 아님 — 소형사 극단 마진
          왜곡 차단). 매출 합 0 이면 null.
        - ``coverageRatio``: opIncome 산출가능 회사 / stage 내 finance-join 회사수 (0~1).
          profit-pool 격자의 결손 노출용 — 0 채움 금지. ★dual-source SSOT: 본 엔진 파생이
          **캐논**, 브라우저 ``industries/{id}.json`` per-node 롤업은 표시용 (커버리지·분모
          상이). 두 source의 값이 다르면 캐논 값을 유지하고 결손을 드러낸다.

    Raises:
        없음 — finance 데이터 없거나 매칭 0 면 빈 DataFrame.

    Example:
        >>> from dartlab.industry.build.financials import buildIndustrySummary
        >>> from dartlab.industry.build.pipeline import loadNodes
        >>> df = buildIndustrySummary(loadNodes(), "semiconductor", year="2024")
        >>> df.select(["공정명", "매출(조)"]).head(3)

    Guide:
        매출/영업이익 단위는 조원. ``buildTimelineSummary`` 가 본 함수를 연도별 호출해 시계열로
        결합.

    When:
        산업 카드의 stage 단위 매출/영업이익 비교가 필요할 때. UI 카드 헤더 / Story 6 막
        narrative 데이터.

    How:
        ``_extractYearly(year)`` → finance × nodes inner join → industryId 필터 → stage 그룹
        집계 → taxonomy stage 한글명 매핑.

    Requires:
        - L1.5 scan: finance.parquet
        - reference: ``industry/taxonomy.getIndustry`` 정적 정의

    See Also:
        - ``dartlab.industry.build.financials.buildTimelineSummary`` : 연도별 시계열
        - ``dartlab.industry.build.financials.attachFinancials`` : nodes revenue 채우기

    AIContext:
        "이 산업의 공정별 시장 규모" 류 답변 데이터. 매출(조) 단독보다 영업이익률 (영업이익/매출)
        파생 인용 권장.
    """
    if year is None:
        observed = _availableAnnualYears(limit=1)
        if not observed:
            return pl.DataFrame()
        year = observed[0]
    fin = _extractYearly(year)
    if fin.height == 0:
        return pl.DataFrame()

    # nodes → DataFrame
    nodesDf = pl.DataFrame(
        {
            "stockCode": [n.stockCode for n in nodes],
            "industry": [n.industry for n in nodes],
            "stage": [n.stage for n in nodes],
        }
    )

    joined = fin.join(nodesDf, on="stockCode", how="inner")
    filtered = joined.filter((pl.col("industry") == industryId) & (pl.col("stage") != ""))

    if filtered.height == 0:
        return pl.DataFrame()

    # stage label 매핑
    from dartlab.industry.taxonomy import getIndustry

    ind = getIndustry(industryId)
    stageLabels = {s.key: s.name for s in ind.stages} if ind else {}

    # revenue·opIncome 둘 다 present 인 행만 revenue-weighted 마진 모집단 (단순평균 왜곡 차단)
    _bothPresent = pl.col("revenue").is_not_null() & pl.col("opIncome").is_not_null()

    result = (
        filtered.group_by("stage")
        .agg(
            [
                pl.col("revenue").sum().alias("_revSum"),
                pl.col("opIncome").sum().alias("_opSum"),
                pl.len().alias("기업수"),
                pl.col("revenue").filter(_bothPresent).sum().alias("_revBoth"),
                pl.col("opIncome").filter(_bothPresent).sum().alias("_opBoth"),
                _bothPresent.sum().alias("_nBoth"),
            ]
        )
        .with_columns(
            [
                (pl.col("_revSum") / 1e12).round(1).alias("매출(조)"),
                (pl.col("_opSum") / 1e12).round(1).alias("영업이익(조)"),
                # revenue-weighted: Σ영업이익 / Σ매출 × 100 (둘 다 present 인 회사만), Σ매출 0 이면 null
                pl.when(pl.col("_revBoth") != 0)
                .then((pl.col("_opBoth") / pl.col("_revBoth") * 100).round(1))
                .otherwise(None)
                .alias("영업이익률(%)"),
                # opIncome 산출가능 회사 / stage finance-join 회사수 (결손 노출, 0 채움 금지)
                (pl.col("_nBoth") / pl.col("기업수")).round(3).alias("coverageRatio"),
            ]
        )
        .sort("매출(조)", descending=True)
    )

    # 공정명 추가
    result = result.with_columns(
        pl.col("stage").replace_strict(stageLabels, default=None, return_dtype=pl.Utf8).alias("공정명")
    )

    return result.select(["stage", "공정명", "매출(조)", "영업이익(조)", "기업수", "영업이익률(%)", "coverageRatio"])


def buildTimelineSummary(
    nodes: list[IndustryNode],
    industryId: str,
    *,
    years: list[str] | None = None,
) -> pl.DataFrame:
    """연도별 공정 매출 추이.

    Capabilities:
        ``buildIndustrySummary`` 를 ``years`` 각 연도에 호출해 결과를 연도 컬럼 첨부 + concat
        해 시계열 long-format DataFrame 반환. 산업의 공정 단위 시계열 비교용.

    Parameters
    ----------
    nodes : list[IndustryNode]
        nodes 리스트.
    industryId : str
        대상 산업 ID.
    years : list[str] | None
        대상 연도 리스트. None 이면 실제 관측 최신 5개 연도.

    Returns
    -------
    pl.DataFrame
        columns: 연도, 공정, 공정명, 매출(조), 영업이익(조), 기업수

    Raises:
        없음 — 모든 연도 빈 결과면 빈 DataFrame.

    Example:
        >>> from dartlab.industry.build.financials import buildTimelineSummary
        >>> from dartlab.industry.build.pipeline import loadNodes
        >>> df = buildTimelineSummary(loadNodes(), "semiconductor")
        >>> df.filter(pl.col("stage") == "memory").select(["연도", "매출(조)"])

    Guide:
        반환 frame 은 long-format (stage × year). UI 시계열 차트 / Story 6 막 "변화" 부분 데이터.

    When:
        산업 stage 단위 시계열 비교가 필요할 때 (단일 연도는 ``buildIndustrySummary``).

    How:
        years 루프 → ``buildIndustrySummary`` 호출 → 연도 컬럼 첨부 → concat → 정렬.

    Requires:
        - L1.5 scan: finance.parquet (years 각각)

    See Also:
        - ``dartlab.industry.build.financials.buildIndustrySummary`` : 단일 연도 집계
        - ``dartlab.industry.build.financials.attachFinancials`` : revenue 첨부

    AIContext:
        "메모리 공정 시장 규모 추이" 류 답변 데이터. 연도 간 차이 (delta) 단독보다 절대값 매출(조)
        과 동반 인용 권장.
    """
    if years is None:
        years = list(reversed(_availableAnnualYears(limit=5)))

    frames: list[pl.DataFrame] = []
    for year in years:
        df = buildIndustrySummary(nodes, industryId, year=year)
        if df.height > 0:
            df = df.with_columns(pl.lit(year).alias("연도"))
            frames.append(df)

    if not frames:
        return pl.DataFrame()

    return (
        pl.concat(frames)
        .select(["연도", "stage", "공정명", "매출(조)", "영업이익(조)", "기업수"])
        .sort(["stage", "연도"])
    )
