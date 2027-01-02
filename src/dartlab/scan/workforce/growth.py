"""급여 성장률 vs 매출 성장률 — 급여-매출 괴리 분석."""

from __future__ import annotations

import polars as pl

from dartlab.providers.dart.finance.accounts import REVENUE_IDS, REVENUE_NMS
from dartlab.providers.dart.finance.periodAmounts import latestAccountValues
from dartlab.scan.io.parquet import (
    financeAccountRows,
    parseNumStr,
    pickBestQuarter,
    scanParquets,
)
from dartlab.scan.workforce.scanner import ANNUAL_FACTOR

_REVENUE = {"revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"})}


def _weightedAvgSalary(group: pl.DataFrame) -> float | None:
    """직원수 가중평균 급여의 연간 환산 금액.

    Parameters
    ----------
    group : pl.DataFrame
        단일 종목, 한 분기의 employee 데이터 (quarter, sm, jan_salary_am 컬럼).

    Returns
    -------
    float | None
        가중평균 급여 (만원/연). 유효 데이터 없으면 None.
    """
    total_emp, total_wsum = 0, 0.0
    for row in group.iter_rows(named=True):
        emp = parseNumStr(row.get("sm"))
        sal = parseNumStr(row.get("jan_salary_am"))
        if emp and emp > 0 and sal and sal > 0:
            total_emp += int(emp)
            total_wsum += emp * sal
    if total_emp > 0:
        return total_wsum / total_emp * ANNUAL_FACTOR.get(group["quarter"][0], 1) / 10000
    return None


def scanSalaryGrowth() -> dict[str, dict]:
    """employee 2개년도 → {종목코드: {급여성장률, 급여_신, 급여_구}}.

    급여는 만원/연 단위 가중평균.

    Returns
    -------
    dict[str, dict]
        {종목코드: info}. 각 info:
            급여성장률 : float — 신/구 평균급여 증감률 (%)
            급여_신 : float — 최신 연도 평균급여 (만원)
            급여_구 : float — 직전 연도 평균급여 (만원)

    Capabilities:
        - employee 2 개년 가중평균 급여 또는 finance IS 2 개년 매출 비교 → 성장률 dict.
          가중평균 → 분기 노이즈 흡수.

    AIContext:
        ``scanWorkforce`` 의 sub-scanner 또는 ``computeSalaryVsRevenue`` 의 source. AI agent 가
        "급여가 매출보다 빨리 늘어난 회사" 같은 인건비 부담 분석 시 본 함수 결과 사용.

    Guide:
        - 직전 연도 데이터 부족 (직원수 < 500 / 매출 0) 종목은 결과 제외.
        - 클램핑 ±500 % (전기 ~0 인 경우 발생하는 수만% noise 차단).

    When:
        ``scanWorkforce`` 진행 또는 ``computeSalaryVsRevenue`` 호출 시.

    How:
        ``scanParquets`` / ``_ensureScanData`` → 2 개년 데이터 추출 → 가중평균 또는 최대값 →
        성장률 계산 → dict / DataFrame 반환.

    Requires:
        - 로컬 ``data/dart/scan/report/employee.parquet`` 또는 ``data/dart/scan/finance.parquet``

    SeeAlso:
        - :func:`computeSalaryVsRevenue` — 본 두 함수의 결합 비교

    Raises
    ------
    polars.PolarsError
        employee report parquet 손상 시.

    Examples
    --------
    >>> from dartlab.scan.workforce.growth import scanSalaryGrowth
    >>> sg = scanSalaryGrowth()
    >>> sg.get("005930", {}).get("급여성장률")
    """
    raw = scanParquets(
        "employee",
        ["stockCode", "year", "quarter", "sm", "jan_salary_am"],
    )
    if raw.is_empty():
        return {}

    years = sorted(raw["year"].unique().to_list(), reverse=True)
    valid_years = []
    for y in years:
        sub = raw.filter(pl.col("year") == y)
        ok = sub.filter(pl.col("jan_salary_am").is_not_null() & (pl.col("jan_salary_am") != "-")).shape[0]
        if ok >= 500:
            valid_years.append(y)
            if len(valid_years) == 2:
                break
    if len(valid_years) < 2:
        return {}

    y_new, y_old = valid_years[0], valid_years[1]
    result: dict[str, dict] = {}
    for code in raw["stockCode"].unique().to_list():
        grp_new = raw.filter((pl.col("stockCode") == code) & (pl.col("year") == y_new))
        grp_old = raw.filter((pl.col("stockCode") == code) & (pl.col("year") == y_old))
        if grp_new.is_empty() or grp_old.is_empty():
            continue
        sal_new = _weightedAvgSalary(pickBestQuarter(grp_new))
        sal_old = _weightedAvgSalary(pickBestQuarter(grp_old))
        if sal_new and sal_old and sal_old > 100:
            growth = (sal_new - sal_old) / sal_old * 100
            result[code] = {
                "급여성장률": round(growth, 1),
                "급여_신": round(sal_new, 0),
                "급여_구": round(sal_old, 0),
            }
    return result


def scanRevenueGrowth() -> dict[str, float]:
    """최근 12개월 매출을 1년 전 시점의 12개월 매출과 비교한다 → {종목코드: 매출성장률(%)}.

    Returns
    -------
    dict[str, float]
        {종목코드: 매출성장률(%)}. 1년 전 매출이 없거나 0 이하인 종목 제외.

    Capabilities:
        - employee 2 개년 가중평균 급여 또는 finance IS 2 개년 매출 비교 → 성장률 dict.
          가중평균 → 분기 노이즈 흡수.

    AIContext:
        ``scanWorkforce`` 의 sub-scanner 또는 ``computeSalaryVsRevenue`` 의 source. AI agent 가
        "급여가 매출보다 빨리 늘어난 회사" 같은 인건비 부담 분석 시 본 함수 결과 사용.

    Guide:
        - 직전 연도 데이터 부족 (직원수 < 500 / 매출 0) 종목은 결과 제외.
        - 클램핑 ±500 % (전기 ~0 인 경우 발생하는 수만% noise 차단).

    When:
        ``scanWorkforce`` 진행 또는 ``computeSalaryVsRevenue`` 호출 시.

    How:
        ``scanParquets`` / ``_ensureScanData`` → 2 개년 데이터 추출 → 가중평균 또는 최대값 →
        성장률 계산 → dict / DataFrame 반환.

    Requires:
        - 로컬 ``data/dart/scan/report/employee.parquet`` 또는 ``data/dart/scan/finance.parquet``

    SeeAlso:
        - :func:`computeSalaryVsRevenue` — 본 두 함수의 결합 비교

    Raises
    ------
    polars.PolarsError
        scan finance.parquet 손상 시.

    Examples
    --------
    >>> from dartlab.scan.workforce.growth import scanRevenueGrowth
    >>> rg = scanRevenueGrowth()
    >>> rg.get("005930")
    """
    rows = financeAccountRows(_REVENUE)
    previous = latestAccountValues(rows, _REVENUE, yearsBack=1).select("stockCode", pl.col("revenue").alias("previous"))
    growth = (
        latestAccountValues(rows, _REVENUE)
        .join(previous, on="stockCode")
        .filter((pl.col("previous") > 0) & pl.col("revenue").is_not_null())
        .select("stockCode", ((pl.col("revenue") / pl.col("previous") - 1) * 100).round(1).alias("growth"))
    )
    return dict(growth.iter_rows())


def computeSalaryVsRevenue(
    salMap: dict[str, dict] | None = None,
    revMap: dict[str, float] | None = None,
) -> pl.DataFrame:
    """급여성장률 vs 매출성장률 → DataFrame.

    Parameters
    ----------
    salMap : dict[str, dict] | None
        ``scanSalaryGrowth`` 결과. None 이면 즉시 호출.
    revMap : dict[str, float] | None
        ``scanRevenueGrowth`` 결과. None 이면 즉시 호출.

    Returns
    -------
    pl.DataFrame
        stockCode : str — 종목코드
        급여성장률 : float — (%)
        매출성장률 : float — (%)
        급여매출괴리 : float — 급여성장률 - 매출성장률 (%p)
        급여>매출 : bool — 급여매출괴리 > 0

    Capabilities:
        - employee 2 개년 가중평균 급여 또는 finance IS 2 개년 매출 비교 → 성장률 dict.
          가중평균 → 분기 노이즈 흡수.

    AIContext:
        ``scanWorkforce`` 의 sub-scanner 또는 ``computeSalaryVsRevenue`` 의 source. AI agent 가
        "급여가 매출보다 빨리 늘어난 회사" 같은 인건비 부담 분석 시 본 함수 결과 사용.

    Guide:
        - 직전 연도 데이터 부족 (직원수 < 500 / 매출 0) 종목은 결과 제외.
        - 클램핑 ±500 % (전기 ~0 인 경우 발생하는 수만% noise 차단).

    When:
        ``scanWorkforce`` 진행 또는 ``computeSalaryVsRevenue`` 호출 시.

    How:
        ``scanParquets`` / ``_ensureScanData`` → 2 개년 데이터 추출 → 가중평균 또는 최대값 →
        성장률 계산 → dict / DataFrame 반환.

    Requires:
        - 로컬 ``data/dart/scan/report/employee.parquet`` 또는 ``data/dart/scan/finance.parquet``

    SeeAlso:
        - :func:`computeSalaryVsRevenue` — 본 두 함수의 결합 비교

    Raises
    ------
    polars.PolarsError
        하위 scan 호출 실패 시 전파.

    Examples
    --------
    >>> from dartlab.scan.workforce.growth import computeSalaryVsRevenue
    >>> df = computeSalaryVsRevenue()
    >>> df.filter(pl.col("급여>매출")).head()
    """
    if salMap is None:
        salMap = scanSalaryGrowth()
    if revMap is None:
        revMap = scanRevenueGrowth()

    _CAP = 500.0  # +-500% 초과 성장률은 의미 없음 (전기 매출 ~0 등)
    rows = []
    for code in salMap:
        if code not in revMap:
            continue
        sg = salMap[code]["급여성장률"]
        rg = revMap[code]
        # 극단값 클램핑 — 전기 매출/급여가 극소일 때 수만% 발생 방지
        sg_c = max(-_CAP, min(_CAP, sg))
        rg_c = max(-_CAP, min(_CAP, rg))
        burden = sg_c - rg_c
        rows.append(
            {
                "stockCode": code,
                "급여성장률": round(sg_c, 1),
                "매출성장률": round(rg_c, 1),
                "급여매출괴리": round(burden, 1),
                "급여>매출": burden > 0,
            }
        )
    return pl.DataFrame(rows)
