"""회사가 제출한 보고서로 결산월을 정하고 사업연도 분기를 달력 분기로 변환한다."""

from __future__ import annotations

from pathlib import Path

import polars as pl


def filedFiscalMonth(pf: Path) -> int:
    """12월 결산으로 등록된 회사가 최근 사업보고서를 제출한 결산월.

    결산월 변경을 신고하면 DART 등록값이 첫 보고서보다 먼저 바뀐다. 메이슨캐피탈은 12월로 등록됐지만 2026년 6월에 2026년
    3월 말 사업보고서를 제출했다. 12월로 계산하면 아직 끝나지 않은 2026년 4분기에 배치된다.

    Parameters:
        pf: raw finance parquet 경로.

    Returns:
        기준 연도 안에 접수했으면 12월 결산이 아니므로 접수월에서 석 달을 뺀 달, 그 밖에는 12.

    Raises:
        없음. 읽을 수 없거나 공시가 없다는 표시만 저장한 파일은 등록된 12월을 사용한다.

    Examples:
        >>> filedFiscalMonth(Path("021880.parquet"))
        3
    """
    try:
        filed = pl.scan_parquet(pf)
        if not {"bsns_year", "reprt_code", "rcept_no"} <= set(filed.collect_schema().names()):
            return 12
        latest = (
            filed.filter(pl.col("reprt_code") == "11011")
            .select(pl.col("bsns_year", "rcept_no").cast(pl.Utf8))
            .drop_nulls()
            .unique()
            .collect(engine="streaming")
            .sort("bsns_year", "rcept_no")
            .tail(1)
            .rows()
        )
    except (pl.exceptions.PolarsError, OSError):
        return 12
    return int(latest[0][1][4:6]) - 3 if latest and latest[0][1].startswith(latest[0][0]) else 12


def _dropShortTerms(df: pl.DataFrame) -> pl.DataFrame:
    """반년이나 석 달마다 결산하는 리츠를 제외한다.

    1·3분기 보고서가 없는 해에 사업보고서의 기수가 둘 이상 는다. 사업보고서가 12개월 금액이 아니어서 연간·분기 금액으로
    비교할 수 없다. SK리츠의 석 달 매출 654억 원이 2026년 연간 매출로 표시됐다.

    Parameters:
        df: ``stockCode`` · ``bsns_year`` · ``reprt_code`` · ``thstrm_nm`` 컬럼을 가진 raw finance DataFrame.

    Returns:
        남은 행. 순서는 입력과 같다.

    Raises:
        없음. 기수를 표시하지 않은 보고서는 판정하지 않는다.

    Examples:
        >>> _dropShortTerms(df)
    """
    if not {"reprt_code", "thstrm_nm"} <= set(df.columns):
        return df
    year = pl.col("bsns_year").cast(pl.Int32, strict=False)
    term = pl.col("thstrm_nm").str.extract(r"(\d+)\s*기").cast(pl.Int32, strict=False)
    jumped = (
        df.group_by("stockCode", year.alias("year"))
        .agg(
            (term - year).filter(pl.col("reprt_code") == "11011").max().alias("ahead"),
            pl.col("reprt_code").is_in(["11013", "11014"]).any().alias("quarterly"),
        )
        .drop_nulls("ahead")
        .sort("stockCode", "year")
        .filter(~pl.col("quarterly") & (pl.col("ahead") > pl.col("ahead").shift(1).over("stockCode")))
    )
    return df.join(jumped, on="stockCode", how="anti")


_FISCAL_Q_MAP = {"1분기": 1, "2분기": 2, "3분기": 3, "4분기": 4}


def calendarizeFiscalColumns(df: pl.DataFrame, fiscalMonth: int | pl.Expr) -> pl.DataFrame:
    """``reprt_nm`` 의 사업연도 분기를 달력 분기로 바꾼다.

    ``bsns_year`` 는 사업연도가 아니라 보고 기간이 끝난 해이므로 그대로 둔다. 3월에 결산하는 신영증권의 2026년 9월 말
    반기보고서는 ``bsns_year`` 가 2026이다. 예전에는 이 값을 사업연도로 보고 한 해 전(2025년 3분기)에 배치해, 12월 결산이
    아닌 회사의 최신 분기가 전년 동기로 계산됐다(2026-12 접수일 1,405건 대조).

    Parameters:
        df: ``stockCode`` · ``bsns_year`` · ``reprt_nm`` 컬럼을 가진 raw finance DataFrame. ``rcept_no`` 가 있으면
            결산월 변경까지 반영한다.
        fiscalMonth: 현재 결산월 1~12. 여러 회사가 섞인 표는 회사별 결산월 열.

    Returns:
        ``reprt_nm`` 이 달력 분기로 바뀐 DataFrame. 사업보고서 여부는 ``reprt_code`` 로 판별한다. 비교할 수 있는 12개월
        금액이 없는 보고서는 제외한다.

    Raises:
        없음. 분기 이름이 아닌 행은 원본 값을 보존한다.

    Examples:
        >>> calendarizeFiscalColumns(df, 12)

    Guide:
        기간이 끝나기 전에 접수된 보고서가 있으면 결산월을 바꾼 회사다(판타지오는 2021년까지 12월 결산). 그해까지의
        보고서는 12월 결산으로 배치한다. 12월 결산으로 바꾼 회사는 그해까지의 보고서를 제외한다. 이전 결산월이 저마다 다르고
        바꾼 해의 사업보고서는 12개월보다 짧다. 9월에 결산하던 아시아종묘의 2025년 사업보고서는 10~12월 석 달 금액이어서,
        연간 금액으로 계산하면 12개월 매출 266억 원이 31억 원이 된다.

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
        ``_fiscalMonthMap`` · ``_dropShortTerms``.
    """
    year = pl.col("bsns_year").cast(pl.Int32, strict=False)
    fq = pl.col("reprt_nm").replace_strict(_FISCAL_Q_MAP, default=None, return_dtype=pl.Int32)
    endMonth = (fiscalMonth + fq * 3 - 1) % 12 + 1
    filed = pl.col("rcept_no").cast(pl.Utf8) if "rcept_no" in df.columns else pl.lit(None, dtype=pl.Utf8)
    filedMonth = filed.str.slice(0, 4).cast(pl.Int32, strict=False) * 12 + filed.str.slice(4, 2).cast(
        pl.Int32, strict=False
    )
    changed = year <= pl.when(filedMonth <= year * 12 + endMonth).then(year).max().over("stockCode")
    calQ = pl.when(changed).then(fq).otherwise((endMonth - 1) // 3 + 1)
    december = fiscalMonth == 12 if isinstance(fiscalMonth, pl.Expr) else pl.lit(fiscalMonth == 12)
    return _dropShortTerms(df.filter((december & changed).fill_null(False).not_())).with_columns(
        pl.when(calQ.is_not_null()).then(pl.format("{}분기", calQ)).otherwise(pl.col("reprt_nm")).alias("reprt_nm")
    )
