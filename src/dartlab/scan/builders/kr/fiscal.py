"""KR scan builder fiscal-month and calendarization helpers."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import polars as pl

from dartlab.providers.dart.finance.fiscal import filedFiscalMonth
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
        DART corpProfile, KIND listing, raw finance 사업보고서 접수일 순서로 결산월을 보강하고, 12월로 등록된 회사는
        실제로 제출한 사업보고서로 확인한다.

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
        ``calendarizeFiscalColumns`` · ``_calendarizeWithFmMap``.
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
            if pf.stem not in result:
                result[pf.stem] = _estimateFiscalMonthFromAnnualFiling(pf) or 12
            elif result[pf.stem] == 12:
                result[pf.stem] = filedFiscalMonth(pf)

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
