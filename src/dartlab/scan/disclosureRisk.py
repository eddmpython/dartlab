"""공시 변화 리스크 탐지 — changes.parquet 기반 선행 위험 시그널.

기존 scan 축(debt, audit)이 "결과"를 보는 반면,
이 축은 공시 "변화 과정"에서 선행 리스크를 탐지한다.

시그널 6개:
- contingentDebt: 우발부채 섹션 증가 (숨겨진 부채)
- chronicYears: 우발부채 3년+ 연속 증가 연수 (만성 리스크)
- riskKeyword: 횡령/배임/과징금/손해배상 신규 등장 (audit 미감지 위험)
- auditStruct: 감사/내부통제 구조 변경 3건 이상
- affiliateChange: 계열/타법인 numeric 변화 (M&A 신호)
- bizPivot: 사업 내용 대규모 변경 (구조 전환)

사용법::

    dartlab.scan("disclosureRisk")              # 전 상장사
    dartlab.scan("disclosureRisk", "005930")    # 삼성전자만
"""

from __future__ import annotations

import polars as pl

from dartlab.core.logger import getLogger

_log = getLogger(__name__)


from dartlab.scan.io.parquet import _ensureScanData

# 심각 키워드 (audit 안전 67%가 미감지 — 실험 107-002 검증)
_SEVERE_KEYWORDS = ["횡령", "배임", "과징금", "손해배상"]


def _gradeRisk(activeCount: int, hasSevereKeyword: bool) -> str:
    """활성 시그널 수 + 심각 키워드 → 위험 등급.

    Parameters
    ----------
    activeCount : int
        활성 시그널 수 (0~6).
    hasSevereKeyword : bool
        심각 키워드(횡령/배임/과징금/손해배상) 신규 등장 여부.

    Returns
    -------
    str
        위험 등급 — "고위험" (심각키워드 or 3+시그널) / "주의" (1+) / "안정" (0).
    """
    if hasSevereKeyword or activeCount >= 3:
        return "고위험"
    if activeCount >= 1:
        return "주의"
    return "안정"


def _calcChronicYears(fullDf: pl.DataFrame) -> pl.DataFrame:
    """전 기간 우발부채 연속 증가 연수 계산."""
    contingent_yearly = (
        fullDf.filter(pl.col("sectionTitle").str.contains("우발부채") & (pl.col("sizeDelta") > 0))
        .group_by(["stockCode", "toPeriod"])
        .agg(pl.col("sizeDelta").sum().alias("delta"))
    )

    if contingent_yearly.is_empty():
        return pl.DataFrame(schema={"stockCode": pl.Utf8, "chronicYears": pl.Int64})

    rows: list[dict] = []
    for code in contingent_yearly["stockCode"].unique().to_list():
        years = contingent_yearly.filter(pl.col("stockCode") == code).height
        if years >= 3:
            rows.append({"stockCode": code, "chronicYears": years})

    return pl.DataFrame(rows) if rows else pl.DataFrame(schema={"stockCode": pl.Utf8, "chronicYears": pl.Int64})


def _calcRiskKeyword(latest: pl.DataFrame, prev: pl.DataFrame) -> pl.DataFrame:
    """리스크 키워드 신규 등장 탐지 (전년 대비 차분).

    Parameters
    ----------
    latest : pl.DataFrame
        최신 기간 changes (preview 컬럼 포함).
    prev : pl.DataFrame
        이전 기간 changes.

    Returns
    -------
    pl.DataFrame
        stockCode : str — 신규 키워드 등장 종목코드
        riskKeyword : int — 1 (플래그)
    """
    now_stocks: set[str] = set()
    prev_stocks: set[str] = set()

    for kw in _SEVERE_KEYWORDS:
        now_stocks |= set(latest.filter(pl.col("preview").str.contains(kw))["stockCode"].unique().to_list())
        prev_stocks |= set(prev.filter(pl.col("preview").str.contains(kw))["stockCode"].unique().to_list())

    new_stocks = now_stocks - prev_stocks
    if not new_stocks:
        return pl.DataFrame(schema={"stockCode": pl.Utf8, "riskKeyword": pl.Int8})

    return pl.DataFrame({"stockCode": list(new_stocks), "riskKeyword": [1] * len(new_stocks)})


def scanDisclosureRisk(*, verbose: bool = True) -> pl.DataFrame:
    """전종목 공시 변화 리스크 스캔.

    changes.parquet에서 최신 기간의 공시 변화를 분석하여 6 개 선행 리스크 시그널과
    종합 등급을 반환한다.

    Parameters
    ----------
    verbose : bool, default True
        진행 라인을 ``logger.info`` 로 출력.

    Returns
    -------
    pl.DataFrame
        stockCode : str — 종목코드
        contingentDebt : int — 우발부채 시그널 (0/1)
        chronicYears : int — 만성 적자 연수
        riskKeyword : int — 리스크 키워드 출현 횟수
        auditStruct : int — 감사 구조 변경 시그널
        affiliateChange : int — 계열 변화 시그널
        bizPivot : int — 사업 전환 시그널
        activeSignals : int — 활성 시그널 총 합산
        grade : str — 종합 등급 (안전/관찰/주의/고위험)

    Raises
    ------
    FileNotFoundError
        changes.parquet 미빌드 (auto-download 로 회복 시도).
    polars.PolarsError
        parquet 손상 시.

    Examples
    --------
    >>> import dartlab
    >>> df = dartlab.scan("disclosureRisk")
    >>> df.filter(pl.col("등급") == "고위험").select(["종목코드", "활성시그널수"])

    Capabilities:
        - changes.parquet 의 최신 fromPeriod→toPeriod row 들에서 6 선행 리스크 시그널 추출:
          우발부채 / 만성적자 / 리스크 키워드 / 감사 구조 변경 / 계열 변화 / 사업 전환.
        - 6 시그널의 활성 합산으로 4 단계 등급 (안전/관찰/주의/고위험).

    AIContext:
        Agent 가 ``dartlab.scan("disclosureRisk")`` 호출 시 본 함수 dispatch. 사업보고서 섹션
        변화 (재무제표 수치 외) 에서 미래 리스크 신호를 조기 발견. AI 가 "최근 우발부채 신고
        회사" 같은 cross-company 질문 source.

    Guide:
        - 최신 기간 자동 탐지: ``toPeriod.max()`` 기준. 이전 기간은 키워드 차분 (신규 키워드 출현) 용.
        - 6 시그널은 독립 — 활성 시그널 ≥ 3 면 고위험. 정책은 본 함수 내부 임계 조절.

    When:
        대시보드 disclosureRisk 카드 빌드 시. 리스크 스크리닝 (선행 신호 기반 watchlist) 시.

    How:
        ``_ensureScanData`` 로 changes.parquet 보장 → 최신/이전 period filter → 6 시그널 함수
        (contingentDebt/chronicYears/...) 호출 → join → activeSignals 합산 → grade 분기.

    Requires:
        - 로컬 ``data/dart/scan/changes.parquet`` (``buildChanges`` 산출)
        - 6 시그널 추출 함수 (동 모듈 private)

    SeeAlso:
        - :func:`dartlab.scan.builders.kr.core.buildChanges` — source 빌드
        - :func:`dartlab.scan.audit.scanAudit` — 감사 단독 axis (본 함수의 보완)
    """
    scanDir = _ensureScanData()
    changesPath = scanDir / "changes.parquet"

    if not changesPath.exists():
        if verbose:
            _log.info("changes.parquet 없음 — 공시리스크 스캔 불가")
        return _emptyDf()

    if verbose:
        _log.info("공시리스크 스캔: changes.parquet 로드...")

    fullDf = pl.read_parquet(str(changesPath))

    # 최신 기간 자동 탐지
    latestTo = fullDf["toPeriod"].max()
    if latestTo is None:
        return _emptyDf()
    if not isinstance(latestTo, (str, int)):
        raise ValueError("changes.parquet의 toPeriod는 결산 연도여야 합니다")
    latestFrom = str(int(latestTo) - 1)
    changes = fullDf.filter((pl.col("fromPeriod") == latestFrom) & (pl.col("toPeriod") == latestTo))

    # 이전 기간 (키워드 차분용)
    prevTo = latestFrom
    prevFrom = str(int(prevTo) - 1)
    prevChanges = fullDf.filter((pl.col("fromPeriod") == prevFrom) & (pl.col("toPeriod") == prevTo))

    if changes.is_empty():
        del fullDf
        return _emptyDf()

    if verbose:
        _log.info(f"  기간: {latestFrom}→{latestTo}, {changes['stockCode'].n_unique()}종목")

    # ── 시그널 계산 ──

    # 1. contingentDebt: 우발부채 섹션 sizeDelta > 0 합
    contingent = (
        changes.filter(pl.col("sectionTitle").str.contains("우발부채") & (pl.col("sizeDelta") > 0))
        .group_by("stockCode")
        .agg(pl.col("sizeDelta").sum().alias("contingentDebt"))
    )

    # 2. chronicYears: 전 기간 우발부채 연속 증가 연수
    chronic = _calcChronicYears(fullDf)

    # 3. riskKeyword: 심각 키워드 신규 등장
    keyword = _calcRiskKeyword(changes, prevChanges)

    del fullDf, prevChanges

    # 4. auditStruct: 감사/내부통제 structural 3건 이상
    auditStruct = (
        changes.filter(
            (pl.col("sectionTitle").str.contains("감사") | pl.col("sectionTitle").str.contains("내부통제"))
            & (pl.col("changeType") == "structural")
        )
        .group_by("stockCode")
        .agg(pl.len().alias("auditStruct"))
        .filter(pl.col("auditStruct") >= 3)
    )

    # 5. affiliateChange: 계열/타법인 numeric 변화
    affiliate = (
        changes.filter(
            (pl.col("sectionTitle").str.contains("계열") | pl.col("sectionTitle").str.contains("타법인출자"))
            & (pl.col("changeType") == "numeric")
        )
        .group_by("stockCode")
        .agg(pl.len().alias("affiliateChange"))
    )

    # 6. bizPivot: 사업의 내용 |sizeDelta| > 5000
    bizPivot = (
        changes.filter(pl.col("sectionTitle").str.contains("사업의") & (pl.col("sizeDelta").abs() > 5000))
        .group_by("stockCode")
        .agg(pl.col("sizeDelta").abs().max().alias("bizPivot"))
    )

    del changes

    # ── 병합 + 등급 ──

    allCodes = pl.DataFrame(
        {
            "stockCode": list(
                set(contingent["stockCode"].to_list())
                | set(chronic["stockCode"].to_list())
                | set(keyword["stockCode"].to_list())
                | set(auditStruct["stockCode"].to_list())
                | set(affiliate["stockCode"].to_list())
                | set(bizPivot["stockCode"].to_list())
            )
        }
    )

    result = allCodes
    for right in [contingent, chronic, keyword, auditStruct, affiliate, bizPivot]:
        result = result.join(right, on="stockCode", how="left")

    result = result.fill_null(0)

    # 활성 시그널 수 (6개)
    result = result.with_columns(
        (
            (pl.col("contingentDebt") > 0).cast(pl.Int8)
            + (pl.col("chronicYears") >= 3).cast(pl.Int8)
            + (pl.col("riskKeyword") > 0).cast(pl.Int8)
            + (pl.col("auditStruct") > 0).cast(pl.Int8)
            + (pl.col("affiliateChange") > 0).cast(pl.Int8)
            + (pl.col("bizPivot") > 0).cast(pl.Int8)
        ).alias("activeSignals")
    )

    # 등급 (심각 키워드는 단독으로도 고위험)
    rows = []
    for row in result.iter_rows(named=True):
        hasSevere = row["riskKeyword"] > 0
        rows.append({**row, "grade": _gradeRisk(row["activeSignals"], hasSevere)})

    result = pl.DataFrame(rows).sort("activeSignals", descending=True)

    if verbose:
        grade_dist = result["grade"].value_counts()
        for r in grade_dist.to_dicts():
            _log.info(f"  {r['grade']}: {r['count']}종목")
        _log.info(f"공시리스크 스캔 완료: {result.height}종목")

    return result


def _emptyDf() -> pl.DataFrame:
    """빈 결과."""
    return pl.DataFrame(
        schema={
            "stockCode": pl.Utf8,
            "contingentDebt": pl.Int64,
            "chronicYears": pl.Int64,
            "riskKeyword": pl.Int8,
            "auditStruct": pl.Int64,
            "affiliateChange": pl.Int64,
            "bizPivot": pl.Int64,
            "activeSignals": pl.Int8,
            "grade": pl.Utf8,
        }
    )


__all__ = ["scanDisclosureRisk"]
