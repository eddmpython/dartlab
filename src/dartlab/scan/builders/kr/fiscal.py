"""KR scan builder fiscal-month and calendarization helpers."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import polars as pl

from dartlab.scan.builders.kr.common import financeDir
from dartlab.scan.builders.kr.corpProfile import _loadFiscalMonthMap


def _fiscalMonthMap() -> dict[str, int]:
    """종목코드 → 결산월(int) SSOT 매핑 — 전종목 cover.

    Parameters:
        없음.

    Returns:
        {종목코드: 결산월 1-12}. 데이터가 없으면 빈 dict.

    Raises:
        없음 — listing/raw finance 접근 실패는 빈 보강으로 흡수한다.

    Examples:
        >>> fm = _fiscalMonthMap()
        >>> fm.get("005930", 12)
        12

    Guide:
        DART corpProfile, KIND listing, raw finance 사업보고서 접수일 순서로 결산월을 보강한다.

    Capabilities:
        12월 결산도 명시 포함해 calendarization caller 가 identity 처리할 수 있게 한다.

    AIContext:
        finance prebuild 와 raw fallback 의 사업연도/분기 비교 기준을 달력 기준으로 통일한다.

    When:
        buildFinance 또는 raw finance fallback 이 결산월 환원을 수행할 때.

    How:
        corp profile map → listing 결산월 → raw annual filing rcept_no 추정 → fallback 12.

    Requires:
        선택적으로 ``scan/corpProfile.parquet``, KIND listing, raw finance parquet.

    SeeAlso:
        ``_calendarizeFiscalColumns`` · ``_calendarizeWithFmMap``.
    """
    result: dict[str, int] = {}
    result.update(_loadCorpProfileMap())

    try:
        from dartlab.gather.krx.listing import getKindList

        li = getKindList()
        if li is not None and not li.is_empty() and "결산월" in li.columns and "종목코드" in li.columns:
            for code, monthStr in li.select(["종목코드", "결산월"]).iter_rows():
                if code in result or not isinstance(monthStr, str):
                    continue
                try:
                    month = int(monthStr.replace("월", ""))
                except (ValueError, AttributeError):
                    continue
                if 1 <= month <= 12:
                    result[code] = month
    except (ImportError, FileNotFoundError, OSError):
        pass

    finDir = financeDir()
    if finDir.exists():
        for pf in finDir.glob("*.parquet"):
            code = pf.stem
            if code in result:
                continue
            estimated = _estimateFiscalMonthFromAnnualFiling(pf)
            result[code] = estimated if estimated is not None else 12

    return result


def _loadCorpProfileMap() -> dict[str, int]:
    """corpProfile.parquet → stockCode → acc_mt 매핑.

    Parameters:
        없음.

    Returns:
        {stockCode: 결산월 1-12}. 파일 없거나 파싱 실패 시 빈 dict.

    Raises:
        없음 — parquet 읽기 실패는 빈 dict 로 흡수한다.

    Examples:
        >>> _loadCorpProfileMap()
        {}

    Guide:
        DART OpenAPI ``companyInfo()`` 의 ``acc_mt`` 를 prefetch 한 권위 source.

    Capabilities:
        ``acc_mt`` 의 ``"12월"``/``"12"`` 변형을 월 정수로 정규화한다.

    AIContext:
        비12월 결산 회사의 캘린더 환원 정확도를 높이는 1순위 소스.

    When:
        ``_fiscalMonthMap`` 생성 첫 단계.

    How:
        ``scan/corpProfile.parquet`` 의 stockCode/acc_mt 컬럼만 streaming collect.

    Requires:
        선택적 ``data/dart/scan/corpProfile.parquet``.

    SeeAlso:
        ``.github/scripts/meta/buildCorpProfile.py``.
    """
    return _loadFiscalMonthMap()


def _estimateFiscalMonthFromAnnualFiling(pf: Path) -> int | None:
    """raw finance parquet → 사업보고서 접수일 기반 결산월 추정.

    Parameters:
        pf: raw finance parquet 경로.

    Returns:
        추정 결산월 1-12. 사업보고서 row 없거나 파싱 실패 시 None.

    Raises:
        없음 — parquet/schema 읽기 실패는 None 으로 흡수한다.

    Examples:
        >>> _estimateFiscalMonthFromAnnualFiling(Path("005930.parquet"))

    Guide:
        사업보고서 접수월 - 3개월을 결산월로 보고 여러 접수일의 최빈값을 채택한다.

    Capabilities:
        listing/corpProfile 누락 종목의 결산월을 raw finance 에서 보강한다.

    AIContext:
        비12월 결산 환원 누락으로 미래 bsns_year 가 생기는 회귀를 줄인다.

    When:
        ``_fiscalMonthMap`` 이 raw finance 파일을 순회할 때.

    How:
        ``reprt_code == "11011"`` 의 ``rcept_no`` 첫 8자리에서 접수월을 추출한다.

    Requires:
        raw finance parquet 에 ``reprt_code`` · ``rcept_no`` 컬럼.

    SeeAlso:
        ``_fiscalMonthMap``.
    """
    try:
        lz = pl.scan_parquet(str(pf))
        schemaNames = lz.collect_schema().names()
        if "reprt_code" not in schemaNames or "rcept_no" not in schemaNames:
            return None
        annual = lz.filter(pl.col("reprt_code") == "11011").select("rcept_no").unique().collect(engine="streaming")
    except (pl.exceptions.PolarsError, OSError):
        return None

    if annual.is_empty():
        return None

    months: list[int] = []
    for rcn in annual["rcept_no"].to_list():
        if not isinstance(rcn, str) or len(rcn) < 8:
            continue
        try:
            rmonth = int(rcn[4:6])
        except ValueError:
            continue
        if 1 <= rmonth <= 12:
            months.append(((rmonth - 3 - 1) % 12) + 1)

    if not months:
        return None
    return Counter(months).most_common(1)[0][0]


_FISCAL_Q_MAP = {"1분기": 1, "2분기": 2, "3분기": 3, "4분기": 4}


def _calendarizeFiscalColumns(df: pl.DataFrame, fiscalMonth: int | pl.Expr) -> pl.DataFrame:
    """``reprt_nm`` 의 사업연도 분기를 달력 분기로 바꾼다.

    ``bsns_year`` 는 사업연도가 아니라 보고 기간이 끝난 해이므로 그대로 둔다. 3월에 결산하는 신영증권의 2026년 9월 말
    반기보고서는 ``bsns_year`` 가 2026이다. 예전에는 이 값을 사업연도로 보고 한 해 전(2025년 3분기)에 배치해, 12월 결산이
    아닌 회사의 최신 분기가 전년 동기로 계산됐다(2026-12 접수일 1,405건 대조).

    Parameters:
        df: ``stockCode`` · ``bsns_year`` · ``reprt_nm`` 컬럼을 가진 raw finance DataFrame. ``rcept_no`` 가 있으면
            결산월 변경까지 반영한다.
        fiscalMonth: 현재 결산월 1~12. 여러 회사가 섞인 표는 회사별 결산월 열.

    Returns:
        ``reprt_nm`` 이 달력 분기로 바뀐 DataFrame. 사업보고서 여부는 ``reprt_code`` 로 판별한다.

    Raises:
        없음. 분기 이름이 아닌 행은 원본 값을 보존한다.

    Examples:
        >>> _calendarizeFiscalColumns(df, 12)

    Guide:
        기간이 끝나기 전에 접수된 보고서가 있으면 결산월을 바꾼 회사다(판타지오는 2021년까지 12월 결산). 그해까지의
        보고서는 12월 결산으로 배치한다.

    Capabilities:
        12월 결산 identity, 비12월 결산 분기 환산, non-quarter row 보존.

    AIContext:
        finance parquet prebuild 가 달력 기간 기준으로 scan/analysis 에 제공되게 한다.

    When:
        ``buildFinance`` 가 종목별 raw finance 를 합본으로 쓰기 직전.

    How:
        ``reprt_nm`` → 사업연도 분기, 결산월 + 석 달 x 분기 → 기간이 끝난 달 → 달력 분기.

    Requires:
        ``stockCode`` · ``bsns_year`` · ``reprt_nm`` 컬럼.

    SeeAlso:
        ``_fiscalMonthMap``.
    """
    year = pl.col("bsns_year").cast(pl.Int32, strict=False)
    fq = pl.col("reprt_nm").replace_strict(_FISCAL_Q_MAP, default=None, return_dtype=pl.Int32)
    endMonth = (fiscalMonth + fq * 3 - 1) % 12 + 1
    filed = pl.col("rcept_no").cast(pl.Utf8) if "rcept_no" in df.columns else pl.lit(None, dtype=pl.Utf8)
    filedMonth = filed.str.slice(0, 4).cast(pl.Int32, strict=False) * 12 + filed.str.slice(4, 2).cast(
        pl.Int32, strict=False
    )
    decemberUntil = pl.when(filedMonth < year * 12 + endMonth).then(year).max().over("stockCode")
    calQ = pl.when(year <= decemberUntil).then(fq).otherwise((endMonth - 1) // 3 + 1)
    return df.with_columns(
        pl.when(calQ.is_not_null()).then(pl.format("{}분기", calQ)).otherwise(pl.col("reprt_nm")).alias("reprt_nm")
    )
