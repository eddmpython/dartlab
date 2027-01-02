"""회사별 재무 금액과 수익성 비율의 계약. 터미널, 산업지도, 산업 집계가 이 값을 표시한다."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.providers.dart.finance.periodAmounts import coveredPeriods
from dartlab.scan.debt.scanner import _debtMix
from dartlab.scan.financial import latest
from dartlab.scan.financial.profitability import profitRatios

pytestmark = pytest.mark.unit

_REPORTS = {3: ("11014", "3분기"), 4: ("11011", "4분기")}
_ACCOUNTS = {
    "revenue": ("CIS", "ifrs-full_Revenue"),
    "netIncome": ("CIS", "ifrs-full_ProfitLoss"),
    "assets": ("BS", "ifrs-full_Assets"),
    "liabilities": ("BS", "ifrs-full_Liabilities"),
    "equity": ("BS", "ifrs-full_Equity"),
}


def _row(stockCode: str, period: str, account: str, amount: float, cumulative: float | None = None, **values) -> dict:
    code, label = _REPORTS[int(period[-1])]
    statement, accountId = _ACCOUNTS[account]
    return {
        "stockCode": stockCode,
        "bsns_year": period[:4],
        "reprt_code": code,
        "reprt_nm": label,
        "sj_div": statement,
        "fs_nm": "연결재무제표",
        "account_id": accountId,
        "account_nm": "",
        "currency": values.get("currency", "KRW"),
        "thstrm_amount": str(amount),
        "thstrm_add_amount": None if cumulative is None else str(cumulative),
    }


def _use(monkeypatch, rows: list[dict], tmp_path) -> None:
    monkeypatch.setattr(latest, "financeAccountRows", lambda _specs: pl.DataFrame(rows, infer_schema_length=None))
    monkeypatch.setattr(latest, "_ensureScanData", lambda: tmp_path)
    latest._annualFinancials.cache_clear()


def test_scanLatestFinancialsCombinesTwelveMonthsWithTheLatestBalance(monkeypatch, tmp_path) -> None:
    """포괄손익계산서만 공시하는 회사도 매출을 계산한다. 2026년 1,218개 회사의 매출이 비어 있었다."""
    rows = [
        _row("000660", "2025Q3", "revenue", 24, 64),
        _row("000660", "2025Q4", "revenue", 97),
        _row("000660", "2026Q3", "revenue", 90, 236),
        _row("000660", "2026Q3", "assets", 300),
        _row("000660", "2026Q3", "liabilities", 0),  # 사조동아원처럼 총계를 0으로 제출한 보고서
    ]
    _use(monkeypatch, rows, tmp_path)
    company = latest.scanLatestFinancials().row(0, named=True)
    assert (company["asOf"], company["revenue"], company["assets"]) == ("2026Q3", 269.0, 300.0)
    # 공시하지 않은 항목을 0이나 다른 값으로 채우지 않는다.
    assert company["netIncome"] is None and company["liabilities"] is None


def test_debtRatioStaysEmptyWhenTheLatestReportHasNoBalanceSheet() -> None:
    """흥국화재 2026년 3분기 보고서에는 재무상태표가 없다. 다른 비율은 비우면서 부채비율만 직전 분기 값으로 표시했다."""
    filed = [_row("000540", "2025Q4", "liabilities", 1_200), _row("000540", "2025Q4", "equity", 100)]
    assert _debtMix(pl.DataFrame(filed, infer_schema_length=None))["000540"]["부채비율"] == 1200.0
    filed.append(_row("000540", "2026Q3", "netIncome", 5, 9))
    assert _debtMix(pl.DataFrame(filed, infer_schema_length=None)) == {}


def test_scanAnnualFinancialsKeepsYearsFiledByMostCompanies(monkeypatch, tmp_path) -> None:
    """3월 결산 회사만 공시한 연도를 시장 전체의 최신 연도로 사용하지 않는다."""
    rows = [
        _row(code, f"{year}Q4", account, amount)
        for code, years in {"A": (2024, 2025), "B": (2024, 2025), "MARCH": (2024, 2025, 2026)}.items()
        for year in years
        for account, amount in (("revenue", year), ("assets", 10))
    ]
    _use(monkeypatch, rows, tmp_path)
    annual = latest.scanAnnualFinancials()
    assert annual["year"].unique().sort().to_list() == [2024, 2025]
    assert annual.filter(pl.col("stockCode") == "A").sort("year")["revenue"].to_list() == [2024.0, 2025.0]
    latest._annualFinancials.cache_clear()


def test_coveredPeriodsDropsPeriodsFiledByAFewCompanies() -> None:
    filed = pl.Series("year", [2023] * 9 + [2024] * 10 + [2025] * 5 + [2026] * 2)
    assert coveredPeriods(filed, 2) == [2024, 2025]
    assert coveredPeriods(filed.clear(), 2) == []


def test_profitRatiosUseOwnersAmountsTogether() -> None:
    """ROE 는 지배주주순이익과 지배주주지분을 함께 사용하고, 구분하지 않은 회사만 전체 금액을 사용한다.

    매출보다 큰 영업손실도 그대로 계산한다. 상한을 두면 HLB(-101.2%) 같은 회사의 이익률이 터미널에만 표시된다.
    """
    million = 1_000_000
    values = pl.DataFrame(
        {
            "_revenue": [1_000 * million, 1_000 * million, 0],
            "_operatingIncome": [100 * million, -2_000 * million, 10 * million],
            "_netIncome": [80 * million, 50 * million, 10 * million],
            "_ownersNetIncome": [30 * million, None, None],
            "_equity": [800 * million, 500 * million, -5 * million],
            "_ownersEquity": [600 * million, None, None],
            "_assets": [1_600 * million, 1_000 * million, 100 * million],
        }
    )
    ratios = profitRatios(values).select("opMargin", "netMargin", "roe", "roa").rows()
    assert ratios == [(10.0, 8.0, 5.0, 5.0), (-200.0, 5.0, 10.0, 5.0), (None, None, None, 10.0)]
