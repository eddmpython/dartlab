"""재무 요약 파일과 산업지도 생성기의 값 계약."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

pytestmark = pytest.mark.unit

_PREBUILD = Path(__file__).resolve().parents[2] / ".github/scripts/prebuild"
_REPORTS = {1: ("11013", "1분기"), 2: ("11012", "2분기"), 3: ("11014", "3분기"), 4: ("11011", "4분기")}


def _load(name: str):
    sys.path.insert(0, str(_PREBUILD))
    try:
        spec = importlib.util.spec_from_file_location(name, _PREBUILD / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(_PREBUILD))
    return module


def _row(code: str, period: str, statement: str, account: str, amount: float, cumulative: float | None = None, **extra):
    report, label = _REPORTS[int(period[-1])]
    return {
        "stockCode": code,
        "bsns_year": period[:4],
        "reprt_code": report,
        "reprt_nm": label,
        "sj_div": statement,
        "fs_nm": "연결재무제표",
        "account_id": account,
        "account_nm": "",
        "currency": extra.get("currency", "KRW"),
        "thstrm_amount": str(amount),
        "thstrm_add_amount": None if cumulative is None else str(cumulative),
    }


def _filings(code: str, **extra) -> list[dict]:
    """2024년과 2025년 사업보고서, 2026년 1·2분기 보고서. 손익은 포괄손익계산서 하나로 제출한다."""
    revenue, cash, assets = (
        "ifrs-full_Revenue",
        "ifrs-full_CashFlowsFromUsedInOperatingActivities",
        "ifrs-full_Assets",
    )
    amounts = [
        ("2024Q4", 90e9, None, 12e9, 500e9),
        ("2025Q4", 1_234_567_890, None, 15e9, 510e9),
        ("2026Q1", 30e9, 30e9, 4e9, 520e9),
        ("2026Q2", 32e9, 62e9, 9e9, 530e9),
    ]
    rows = []
    for period, sales, cumulative, ocf, total in amounts:
        rows += [
            _row(code, period, "CIS", revenue, sales, cumulative, **extra),
            _row(code, period, "CF", cash, ocf, **extra),
            _row(code, period, "BS", assets, total, **extra),
        ]
    return rows


@pytest.fixture(scope="module")
def rows() -> pl.DataFrame:
    return pl.DataFrame(
        [*_filings("000001"), *_filings("000002"), *_filings("000003", currency="USD")], infer_schema_length=None
    )


def test_annual_file_reads_single_income_statement_and_keeps_small_amounts(rows) -> None:
    finance = _load("buildFinanceJson").buildFinance(rows)

    assert finance["years"] == ["2024", "2025"]
    # 12억 원이 0.00조로 반올림되던 회사가 흑자 555개였다.
    assert finance["companies"]["000001"]["is"]["sales"] == [0.09, 0.001235]


def test_company_closing_in_march_keeps_its_own_years(rows) -> None:
    """3월에 결산하는 회사는 2026년 3월에 끝난 해의 사업보고서를 12월 결산 회사보다 먼저 공시한다."""
    march = [
        _row("000004", f"{year}Q1", statement, account, amount) | {"reprt_code": "11011"}
        for year, sales in ((2025, 80e9), (2026, 95e9))
        for statement, account, amount in (("CIS", "ifrs-full_Revenue", sales), ("BS", "ifrs-full_Assets", 300e9))
    ]
    finance = _load("buildFinanceJson").buildFinance(pl.concat([rows, pl.DataFrame(march)], how="diagonal_relaxed"))

    assert finance["years"] == ["2024", "2025"]
    assert "years" not in finance["companies"]["000001"]
    company = finance["companies"]["000004"]
    assert (company["years"], company["is"]["sales"]) == (["2025", "2026"], [0.08, 0.095])


def test_quarter_file_ends_at_the_latest_filed_quarter(rows) -> None:
    quarters = _load("buildFinanceJson").buildQuarters(rows)

    assert quarters["periods"] == ["24Q4", "25Q4", "26Q1", "26Q2"]
    company = quarters["companies"]["000001"]
    assert company["is"]["sales"][-2:] == [0.03, 0.032]
    # 현금흐름표는 누적 금액이므로 2분기는 누적 90억에서 1분기 40억을 뺀 금액이다.
    assert company["cf"]["ocf"][-2:] == [0.004, 0.005]


def test_foreign_currency_filers_are_not_shown_as_won(rows) -> None:
    builder = _load("buildFinanceJson")

    assert sorted(builder.buildFinance(rows)["companies"]) == ["000001", "000002"]
    assert sorted(builder.buildQuarters(rows)["companies"]) == ["000001", "000002"]


def test_us_file_keeps_small_companies_and_drops_partial_years(tmp_path: Path) -> None:
    """매출 1,200만 달러가 0.0으로 표시되던 회사가 1,174개였다. 일부만 제출한 연도는 열로 만들지 않는다."""
    import json

    columns = ["sales", "operating_profit", "net_profit", "total_assets", "total_liabilities"]
    filed = [(ticker, year) for ticker in ("AAA", "BBB", "CCC") for year in (2024, 2025)] + [("AAA", 2026)]
    frame = pl.DataFrame(
        [{"stockCode": ticker, "fy": year, **dict.fromkeys(columns, 12_000_000.0)} for ticker, year in filed]
    )
    source, out = tmp_path / "finance.parquet", tmp_path / "finance-us.json"
    frame.write_parquet(source)

    assert _load("buildFinanceJsonUs").build(source, out) == 3
    finance = json.loads(out.read_text(encoding="utf-8"))
    assert finance["years"] == ["2024", "2025"]
    assert finance["companies"]["AAA"]["is"]["sales"] == [0.000012, 0.000012]


def test_map_revenue_is_last_twelve_months_and_empty_for_foreign_currency(monkeypatch) -> None:
    from dartlab.industry.types import IndustryNode

    builder = _load("buildIndustryMap")
    nodes = [
        IndustryNode(stockCode=code, corpName=code, industry="machinery", stage="", role="", revenue=7.0)
        for code in ("000001", "000002", "000003")
    ]
    latest = {
        "000001": {"currency": "KRW", "revenue": 120.0},
        "000002": {"currency": "USD", "revenue": 120.0},
    }
    monkeypatch.setattr(builder, "pipeline", SimpleNamespace(loadNodes=lambda: nodes))
    monkeypatch.setattr(builder, "loadLatest", lambda: latest)

    assert [node.revenue for node in builder.loadNodes()] == [120.0, None, 7.0]


def test_map_stops_when_market_listing_is_missing(monkeypatch) -> None:
    """시장구분을 읽지 못하면 2,664개를 비운 채 발행하지 않고 중단한다."""
    builder = _load("buildIndustryMap")
    monkeypatch.setattr(builder, "loadKindMirror", lambda: None)
    with pytest.raises(RuntimeError, match="시장구분"):
        builder.loadMarkets()

    listing = pl.DataFrame({"종목코드": ["5930", "035420", "1"], "시장구분": ["유가", "코스닥", None]})
    monkeypatch.setattr(builder, "loadKindMirror", lambda: listing)
    assert builder.loadMarkets() == {"005930": "유가증권", "035420": "코스닥"}
