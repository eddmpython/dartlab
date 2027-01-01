"""전년 대비 변화의 비교 기간 계약. 스캔, 터미널, 산업지도와 변화 목록이 이 값을 표시한다."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.scan.financial import delta

pytestmark = pytest.mark.unit

_MILLION = 1_000_000


def _rows(reports: dict[str, tuple[int, int, int, int]]) -> pl.DataFrame:
    """``"2026Q3" → (석 달 매출, 누적 매출, 누적 순이익, 자본)``. 사업보고서는 연간 금액이다."""
    codes = {"3": ("11014", "3분기"), "4": ("11011", "4분기")}
    rows = []
    for period, (quarter, cumulative, netIncome, equity) in reports.items():
        code, label = codes[period[-1]]
        annual = code == "11011"
        for statement, account, amount, total in [
            ("CIS", "ifrs-full_Revenue", cumulative if annual else quarter, cumulative),
            ("CIS", "ifrs-full_ProfitLoss", netIncome, netIncome),
            ("BS", "ifrs-full_Equity", equity, None),
            ("BS", "ifrs-full_Liabilities", equity * 2, None),
        ]:
            rows.append(
                {
                    "stockCode": "A",
                    "bsns_year": period[:4],
                    "reprt_code": code,
                    "reprt_nm": label,
                    "sj_div": statement,
                    "fs_nm": "연결재무제표",
                    "account_id": account,
                    "account_nm": "",
                    "thstrm_amount": str(amount * _MILLION),
                    "thstrm_add_amount": None if annual or total is None else str(total * _MILLION),
                }
            )
    return pl.DataFrame(rows, infer_schema_length=None)


def _changes(monkeypatch, reports: dict[str, tuple[int, int, int, int]]) -> dict[str, dict]:
    monkeypatch.setattr(delta, "financeAccountRows", lambda _specs: _rows(reports))
    return delta.computeYoyDelta()


def test_revenueComparesTheSameQuarterAndRatiosCompareTwelveMonths(monkeypatch) -> None:
    changes = _changes(
        monkeypatch,
        {
            "2024Q3": (100, 300, 30, 400),
            "2024Q4": (0, 400, 40, 400),
            "2025Q3": (120, 340, 34, 400),
            "2025Q4": (0, 500, 50, 500),
            "2026Q3": (300, 900, 180, 600),
        },
    )["A"]
    assert (changes["asOf"], changes["priorAsOf"]) == ("2026Q3", "2025Q3")
    assert changes["revenueYoyPct"] == 150.0  # 300 / 120. 연간이나 누적끼리 비교하지 않는다.
    assert changes["netMarginDelta"] == 8.5  # (180+50-34)/(900+500-340)=18.5% - (34+40-30)/(340+400-300)=10.0%
    assert changes["roeDelta"] == 21.7  # 196/600 - 44/400
    assert changes["debtRatioDelta"] == 0.0
    assert changes["opMarginDelta"] is None


def test_companyWithoutAYearAgoBaseIsOmitted(monkeypatch) -> None:
    assert _changes(monkeypatch, {"2026Q3": (300, 900, 180, 600)}) == {}
