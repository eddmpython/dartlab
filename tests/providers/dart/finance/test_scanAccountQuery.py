"""공개 계정 조회와 비율 계산에서 같은 원천 조회를 사용한다."""

from importlib import import_module

import polars as pl
import pytest

pytestmark = pytest.mark.unit


def testAccountAndRatioShareQuery():
    query = import_module("dartlab.providers.dart.finance.scanAccountQuery")
    facade = import_module("dartlab.providers.dart.finance.scanAccount")
    ratios = import_module("dartlab.providers.dart.finance.scanRatio")
    assert facade.scanAccount is ratios.scanAccount is query.scanAccount
    assert facade.scanAccountList is query.scanAccountList
    assert facade._scanAccountFromMerged is query._scanAccountFromMerged
    assert facade.scanRatio is ratios.scanRatio


def _query(rows, sjDiv, account, freq):
    query = import_module("dartlab.providers.dart.finance.scanAccountQuery")
    columns = ("bsns_year", "reprt_nm", "reprt_code", "thstrm_amount", "thstrm_add_amount")
    frame = pl.DataFrame(
        [
            {"stockCode": "001720", "sj_div": sjDiv, "fs_nm": "연결재무제표", "account_id": account, "account_nm": ""}
            | dict(zip(columns, row))
            for row in rows
        ]
    )
    result = query._scanAccountFromMerged(None, "", sjDiv, [sjDiv], "CFS", {account}, freq=freq, lazyFrame=frame.lazy())
    return {} if result is None else dict(result.sort("period").select("period", "amount").rows())


def testAnnualAndQuartersFollowTheReportNotTheCalendarQuarter():
    """3월에 결산하는 신영증권. 사업보고서는 달력 1분기이고, 달력 4분기는 3분기보고서다."""
    rows = [
        ("2025", "3분기", "11012", "60", "130"),
        ("2025", "4분기", "11014", "50", "180"),
        ("2026", "1분기", "11011", "240", None),
        ("2026", "3분기", "11012", "90", "170"),
    ]
    assert _query(rows, "IS", "ifrs-full_Revenue", "Y") == {"2026": 240.0}
    expected = {"2025Q3": 60.0, "2025Q4": 50.0, "2026Q1": 60.0, "2026Q3": 90.0}
    assert _query(rows, "IS", "ifrs-full_Revenue", "Q") == expected


def testQuarterlyCashFlowIsNotTheYearToDateAmount():
    """현금흐름은 연초 누적으로 공시한다(SK하이닉스 2026년 영업활동현금흐름, 조 원). 직전 분기가 없으면 비운다."""
    rows = [
        ("2025", "4분기", "11011", "60", None),
        ("2026", "1분기", "11013", "26", None),
        ("2026", "2분기", "11012", "92", None),
        ("2026", "3분기", "11014", "146", None),
    ]
    cash = _query(rows, "CF", "ifrs-full_CashFlowsFromUsedInOperatingActivities", "Q")
    assert cash == {"2026Q1": 26.0, "2026Q2": 66.0, "2026Q3": 54.0}


def testCumulativeWrittenInTheQuarterColumnIsSubtracted():
    rows = [("2026", "2분기", "11012", "90", "179"), ("2026", "3분기", "11014", "313", "313")]
    assert _query(rows, "IS", "ifrs-full_Revenue", "Q") == {"2026Q2": 90.0, "2026Q3": 134.0}
