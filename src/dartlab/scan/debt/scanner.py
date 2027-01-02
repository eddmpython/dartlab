"""부채 구조 스캔 — corporateBond 만기 + finance BS 부채비율."""

from __future__ import annotations

import polars as pl

from dartlab.providers.dart.finance.accounts import EQ_IDS, EQ_NMS, LIABILITY_IDS, LIABILITY_NMS, NI_IDS, NI_NMS
from dartlab.providers.dart.finance.periodAmounts import latestAccountValues
from dartlab.scan.io.parquet import (
    financeAccountRows,
    latestDataRows,
    parseNumStr,
    scanParquets,
)

# 순이익은 가장 최근 보고서를 정하는 데만 쓴다. 재무상태표가 빠진 보고서(흥국화재 2026년 3분기)를 직전 분기 잔액으로
# 대신하지 않는다.
_DEBT_ACCOUNTS = {
    "netIncome": (NI_IDS, NI_NMS, {"IS", "CIS"}),
    "liabilities": (LIABILITY_IDS, LIABILITY_NMS, {"BS"}),
    "equity": (EQ_IDS, EQ_NMS, {"BS"}),
}


def scanBonds() -> dict[str, dict]:
    """전종목 사채 잔액 스캔.

    합계(remndr_exprtn2) 행 기준. 잔액이 0보다 큰 기업만 반환.

    Returns
    -------
    dict[str, dict]
        {종목코드: info} 매핑. 각 info:
            사채잔액 : float — 사채 총잔액 (백만원)
            단기잔액 : float — 1년 이내 만기 잔액 (백만원)
            단기비중 : float — 단기잔액/사채잔액 (%)

    Capabilities:
        - 종목별 사채잔액 / 단기사채 (CP 포함) / 부채비율 추출. ``scanDebt`` 의 sub-scanner.

    AIContext:
        ``scanDebt`` 내부 사용. AI agent 가 직접 호출하지 않음.

    Guide:
        - 사채잔액 0 인 종목은 결과 dict 에서 제외.
        - 단기비중 = 단기잔액 / 사채잔액 (%). > 50 % 면 단기 리파이낸싱 리스크.

    When:
        ``scanDebt`` 진행 단계 안에서.

    How:
        report parquet → 종목별 group → 합계 row 또는 만기별 row 합산.

    Requires:
        - 로컬 ``data/dart/scan/report/{corporateBond,shortTermBond}.parquet`` 또는
          ``data/dart/scan/finance.parquet``

    SeeAlso:
        - :func:`dartlab.scan.debt.scanDebt` — sub-scanner 통합

    Raises
    ------
    polars.PolarsError
        corporateBond report parquet 손상 시.

    Examples
    --------
    >>> from dartlab.scan.debt.scanner import scanBonds
    >>> bonds = scanBonds()
    >>> bonds.get("005930", {}).get("사채잔액")
    """
    raw = scanParquets(
        "corporateBond",
        ["stockCode", "year", "quarter", "remndr_exprtn2", "sm", "yy1_below"],
    )
    if raw.is_empty():
        return {}

    years_desc = sorted(raw["year"].unique().to_list(), reverse=True)
    latest_year = None
    for y in years_desc:
        sub = raw.filter(pl.col("year") == y)
        ok = sub.filter(pl.col("sm").is_not_null() & (pl.col("sm") != "-") & (pl.col("sm") != "")).shape[0]
        if ok >= 200:
            latest_year = y
            break
    if latest_year is None:
        return {}

    latest = raw.filter(pl.col("year") == latest_year)
    totals = latest.filter(pl.col("remndr_exprtn2") == "합계")
    if totals.is_empty() or totals["stockCode"].n_unique() < 50:
        totals = latest

    result: dict[str, dict] = {}
    for code, group in totals.group_by("stockCode"):
        code_val = code[0]
        total_amount = 0
        short_term = 0
        for row in group.iter_rows(named=True):
            sm = parseNumStr(row.get("sm"))
            y1 = parseNumStr(row.get("yy1_below"))
            if sm and sm > 0:
                total_amount = max(total_amount, sm)
            if y1 and y1 > 0:
                short_term = max(short_term, y1)
        if total_amount > 0:
            result[code_val] = {
                "사채잔액": total_amount,
                "단기잔액": short_term,
                "단기비중": round(short_term / total_amount * 100, 1),
            }
    return result


def scanDebtSecurities() -> dict[str, dict]:
    """전종목 채무증권 발행실적 스캔 (조달활동 강도 + 조달비용).

    debtSecurities apiType 에서 종목별 최신 연도 채무증권(회사채 등) 발행 액면총액 합계와
    평균 표면이자율을 집계한다. 발행액이 클수록 시장성 차입 조달 의존이 크고, 이자율은 조달비용.

    Returns
    -------
    dict[str, dict]
        {종목코드: {채무증권발행액(원), 채무증권평균이자율(%)|None}}. 발행 없는 종목 제외.

    Capabilities:
        - debtSecurities report 프리빌드에서 종목별 최신연도 액면총액 합산 + 이자율 평균. scanDebt sub-scanner.

    AIContext:
        ``scanDebt`` 내부. 시장성 차입 조달 규모/비용 스크리닝 source.

    Guide:
        - 액면총액 0 종목 제외. 이자율은 0~30% 범위만 (이상치 방어).

    When:
        ``scanDebt`` 진행 단계 안에서.

    How:
        report parquet 종목별 최신연도 group 후 facvalu_totamt 합산 + intrt 평균.

    Requires:
        - 로컬 ``data/dart/scan/report/debtSecurities.parquet`` (``buildReport``)

    SeeAlso:
        - :func:`dartlab.scan.debt.scanDebt` (sub-scanner 통합)

    Raises
    ------
    polars.PolarsError
        debtSecurities report parquet 손상 시.

    Examples
    --------
    >>> from dartlab.scan.debt.scanner import scanDebtSecurities
    >>> scanDebtSecurities().get("005930", {}).get("채무증권발행액")
    """
    raw = scanParquets(
        "debtSecurities",
        ["stockCode", "year", "facvalu_totamt", "intrt", "scrits_knd_nm"],
    )
    if raw.is_empty() or "facvalu_totamt" not in raw.columns:
        return {}
    result: dict[str, dict] = {}
    for code, group in raw.group_by("stockCode"):
        codeVal = code[0]
        latest = latestDataRows(group, "facvalu_totamt")
        if latest.is_empty():
            continue
        total = 0.0
        rates: list[float] = []
        for row in latest.iter_rows(named=True):
            amt = parseNumStr(row.get("facvalu_totamt"))
            if amt and amt > 0:
                total += amt
            rate = parseNumStr(row.get("intrt"))
            if rate is not None and 0 < rate < 30:
                rates.append(rate)
        if total > 0:
            result[codeVal] = {
                "채무증권발행액": total,
                "채무증권평균이자율": round(sum(rates) / len(rates), 2) if rates else None,
            }
    return result


def scanShortDebt() -> dict[str, dict]:
    """전종목 단기사채 + 기업어음 스캔.

    회사채(corporateBond)와 별도로, 기업어음/단기사채의 실질 단기 부채 노출을 측정한다.

    Returns
    -------
    dict[str, dict]
        {종목코드: info} 매핑. 각 info:
            단기사채잔액 : float — 단기사채 잔액 (백만원)
            CP잔액 : float — 기업어음 잔액 (백만원)
            단기채무합계 : float — 단기사채 + CP 합산 (백만원)

    Capabilities:
        - 종목별 사채잔액 / 단기사채 (CP 포함) / 부채비율 추출. ``scanDebt`` 의 sub-scanner.

    AIContext:
        ``scanDebt`` 내부 사용. AI agent 가 직접 호출하지 않음.

    Guide:
        - 사채잔액 0 인 종목은 결과 dict 에서 제외.
        - 단기비중 = 단기잔액 / 사채잔액 (%). > 50 % 면 단기 리파이낸싱 리스크.

    When:
        ``scanDebt`` 진행 단계 안에서.

    How:
        report parquet → 종목별 group → 합계 row 또는 만기별 row 합산.

    Requires:
        - 로컬 ``data/dart/scan/report/{corporateBond,shortTermBond}.parquet`` 또는
          ``data/dart/scan/finance.parquet``

    SeeAlso:
        - :func:`dartlab.scan.debt.scanDebt` — sub-scanner 통합

    Raises
    ------
    polars.PolarsError
        shortTermBond · commercialPaper report parquet 손상 시.

    Examples
    --------
    >>> from dartlab.scan.debt.scanner import scanShortDebt
    >>> short = scanShortDebt()
    >>> short.get("005930", {}).get("단기채무합계")
    """
    stb = scanParquets(
        "shortTermBond",
        ["stockCode", "year", "quarter", "sm"],
    )
    cp = scanParquets(
        "commercialPaper",
        ["stockCode", "year", "quarter", "sm"],
    )

    result: dict[str, dict] = {}

    # 단기사채
    if not stb.is_empty():
        for code, group in stb.group_by("stockCode"):
            codeVal = code[0]
            best = 0
            for row in group.iter_rows(named=True):
                val = parseNumStr(row.get("sm"))
                if val and val > best:
                    best = val
            if best > 0:
                result.setdefault(codeVal, {})["단기사채잔액"] = best

    # 기업어음
    if not cp.is_empty():
        for code, group in cp.group_by("stockCode"):
            codeVal = code[0]
            best = 0
            for row in group.iter_rows(named=True):
                val = parseNumStr(row.get("sm"))
                if val and val > best:
                    best = val
            if best > 0:
                result.setdefault(codeVal, {})["CP잔액"] = best

    # 합산
    for code, d in result.items():
        d["단기채무합계"] = (d.get("단기사채잔액") or 0) + (d.get("CP잔액") or 0)

    return result


def scanDebtMix() -> dict[str, dict]:
    """전종목 부채 구성 스캔.

    부채비율 = 최신 기말의 부채총계 / 자본총계 x 100.

    Returns
    -------
    dict[str, dict]
        {종목코드: info} 매핑. 각 info:
            총부채 : float — 부채총계 (원)
            부채비율 : float | None — 부채비율 (%)

    Capabilities:
        - 종목별 사채잔액 / 단기사채 (CP 포함) / 부채비율 추출. ``scanDebt`` 의 sub-scanner.

    AIContext:
        ``scanDebt`` 내부 사용. AI agent 가 직접 호출하지 않음.

    Guide:
        - 사채잔액 0 인 종목은 결과 dict 에서 제외.
        - 단기비중 = 단기잔액 / 사채잔액 (%). > 50 % 면 단기 리파이낸싱 리스크.

    When:
        ``scanDebt`` 진행 단계 안에서.

    How:
        report parquet → 종목별 group → 합계 row 또는 만기별 row 합산.

    Requires:
        - 로컬 ``data/dart/scan/report/{corporateBond,shortTermBond}.parquet`` 또는
          ``data/dart/scan/finance.parquet``

    SeeAlso:
        - :func:`dartlab.scan.debt.scanDebt` — sub-scanner 통합

    Raises
    ------
    polars.PolarsError
        scan finance.parquet 손상 시.

    Examples
    --------
    >>> from dartlab.scan.debt.scanner import scanDebtMix
    >>> mix = scanDebtMix()
    >>> mix.get("005930", {}).get("부채비율")
    """
    return _debtMix(financeAccountRows(_DEBT_ACCOUNTS))


def _debtMix(rows: pl.DataFrame) -> dict[str, dict]:
    """계정 행에서 회사별 최신 기말의 총부채(원)와 부채비율(%)을 계산한다."""
    values = latestAccountValues(rows, _DEBT_ACCOUNTS).filter(pl.col("liabilities") > 0)
    return {
        code: {
            "총부채": liabilities,
            "부채비율": round(liabilities / equity * 100, 1) if equity is not None and equity > 0 else None,
        }
        for code, liabilities, equity in values.select("stockCode", "liabilities", "equity").iter_rows()
    }
