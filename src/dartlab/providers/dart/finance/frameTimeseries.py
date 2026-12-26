"""이미 검증된 DART finance frame을 분기 시계열로 변환한다."""

from __future__ import annotations

import polars as pl


def buildTimeseriesFromFrame(
    df: pl.DataFrame,
    *,
    stockCode: str | None = None,
    fsDivPref: str = "CFS",
    asOf: str | None = None,
) -> tuple[dict[str, dict[str, list[float | None]]], list[str]] | None:
    """검증된 DART finance frame을 loader 호출 없이 분기 시계열로 만든다.

    Args:
        df: 동일 회사의 DART finance 원천 행.
        stockCode: Mapping ledger에 기록할 선택적 종목코드.
        fsDivPref: 시트별 우선 재무제표 구분.
        asOf: 접수일 기준 상한(YYYY-MM-DD 또는 YYYYMMDD).

    Returns:
        분기별 statement series와 period 목록. 유효 행이 없으면 ``None``.

    Raises:
        ValueError: 기준일이 잘못된 경우.

    Example:
        ``buildTimeseriesFromFrame(frame, stockCode="005930")``.
    """

    from dartlab.providers.dart.finance.pivot import (
        _normalizeFinanceFrame,
        _pivotToSeries,
    )

    # 서로 다른 회사의 누적액 또는 요청 회사와 다른 원문을 같은 분기로 표시하지 않는다.
    if "stock_code" in df.columns:
        codes = df.get_column("stock_code").drop_nulls().unique()
        if len(codes) > 1 or (len(codes) == 1 and stockCode and str(codes[0]) != stockCode):
            return None

    result = _normalizeFinanceFrame(df, str(fsDivPref).strip() or "CFS", asOf)
    if result is None:
        return None
    normalized, periods = result
    return _pivotToSeries(normalized, periods, stockCode=stockCode), periods
