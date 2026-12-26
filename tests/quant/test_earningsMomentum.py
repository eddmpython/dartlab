from __future__ import annotations

import polars as pl


def testCalcEarningsAcceptsConsolidatedCisRows(monkeypatch) -> None:
    from dartlab.quant.signal import earningsMomentum

    frame = pl.DataFrame(
        {
            "stockCode": ["005930", "005930", "005930"],
            "bsns_year": ["2022", "2023", "2024"],
            "sj_div": ["CIS", "CIS", "CIS"],
            "account_nm": ["영업이익", "영업이익", "영업이익"],
            "thstrm_amount": ["100", "120", "180"],
        }
    )
    monkeypatch.setattr(earningsMomentum, "loadScanParquet", lambda name, market: frame.lazy())
    monkeypatch.setattr(earningsMomentum, "extractAnnualConsolidated", lambda value: value)
    monkeypatch.setattr(earningsMomentum, "isEdgarSchema", lambda value: False)

    result = earningsMomentum.calcEarnings("005930", market="KR")

    assert result["years"] == ["2022", "2023", "2024"]
    assert result["latestOpIncome"] == 180.0
    assert "error" not in result


def testEarningsCutoffUsesReceiptDateAndExcludesContinuingOperations(monkeypatch) -> None:
    from dartlab.quant.signal import earningsMomentum

    frame = pl.DataFrame(
        {
            "bsns_year": ["2021", "2022", "2023", "2023", "2023", "2024"],
            "rcept_no": [
                "20220308000798",
                "20230307000542",
                "20240312000736",
                "20240312000736",
                "20240312000736",
                "20250311001085",
            ],
            "account_nm": ["영업이익 (손실)", "영업손익", "영업이익", "계속영업이익(손실)", "계속영업이익", "영업이익"],
            "account_id_std": [
                None,
                None,
                "operating_profit",
                "profit_from_continuing_operations",
                None,
                "operating_profit",
            ],
            "thstrm_amount": [
                "51633856000000",
                "43376630000000",
                "6566976000000",
                "15487100000000",
                "15487100000000",
                "32725961000000",
            ],
        }
    ).with_columns(stockCode=pl.lit("005930"), sj_div=pl.lit("IS"))
    monkeypatch.setattr(earningsMomentum, "loadScanParquet", lambda name, market: frame.lazy())

    before = earningsMomentum.calcEarnings("005930", market="KR", asOf="2024-03-11")
    filed = earningsMomentum.calcEarnings("005930", market="KR", asOf="2024-03-12")

    assert before["years"] == ["2021", "2022"]
    assert filed["years"] == ["2021", "2022", "2023"]
    assert filed["latestOpIncome"] == 6566976000000.0


def testHistoricalFinanceRequiresValidPublicationDate() -> None:
    from dartlab.quant.screen.dataAccess import filterPublishedFinance

    unknown = pl.DataFrame({"fy": [2023]}).lazy()
    assert filterPublishedFinance(unknown, "2024-06-30").collect().is_empty()
    assert filterPublishedFinance(unknown, None) is unknown
    receipts = pl.DataFrame({"rcept_no": [None, "20240230000736", "20240312"]}).lazy()
    assert filterPublishedFinance(receipts, "2024-06-30").collect().is_empty()
    filings = pl.DataFrame({"filed": ["2024-06-30", "2024-07-01", None]}).lazy()
    assert filterPublishedFinance(filings, "2024-06-30").collect()["filed"].to_list() == ["2024-06-30"]
