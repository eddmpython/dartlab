"""발행 전 숫자 검사 회귀. 2026년에 실제로 발행됐던 잘못된 파일의 형태가 차단되는지 확인한다."""

from __future__ import annotations

import copy
import importlib.util
from datetime import date
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_SCRIPT = Path(__file__).resolve().parents[2] / ".github/scripts/prebuild/checkDashboardNumbers.py"
_TODAY = date(2027, 1, 1)
_YEARS = ["2021", "2022", "2023", "2024", "2025"]
_PERIODS = ["25Q3", "25Q4", "26Q1", "26Q2", "26Q3"]


@pytest.fixture(scope="module")
def check():
    spec = importlib.util.spec_from_file_location("checkDashboardNumbers", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def published(check) -> dict:
    """검사를 통과하는 최소 발행본. 회사 2,000개와 대표 회사의 공시 금액을 담는다."""
    codes = [f"{i:06d}" for i in range(1, 2_001)]

    def income(size: int) -> dict:
        return {"sales": [1.0] * size, "op": [0.1] * size, "net": [0.08] * size}

    finance = {c: {"is": income(5), "bs": {"totals": {"totalAsset": [2.0] * 5}}} for c in codes}
    quarters = {
        c: {"is": {**income(5), "sales": [1.0, 1.0, 1.1, 1.2, 1.5]}, "bs": {"totalAsset": [2.0] * 5}} for c in codes
    }
    for code, period, _receipt, *amounts in check.FILED:
        companies, periods = (quarters, _PERIODS) if "Q" in period else (finance, _YEARS)
        row = companies.setdefault(code, copy.deepcopy(companies["000001"]))["is"]
        for key, amount in zip(("sales", "op", "net"), amounts, strict=True):
            row[key][periods.index(period)] = None if amount is None else float(f"{amount / 1e12:.6g}")
    nodes = [
        {
            "id": c,
            "market": "유가증권",
            "revenue": 4.8e12,
            "revenueYoyPct": 50.0,
            "latest": {"asOf": "2026Q3", "currency": "KRW"},
        }
        for c in codes
    ]
    return {
        "finance": {"years": _YEARS, "companies": finance},
        "quarters": {"periods": _PERIODS, "companies": quarters},
        "ecosystem": {"nodes": nodes},
    }


def _failures(check, files: dict) -> list[str]:
    return [
        *check.checkFinance(files["finance"], files["quarters"], _TODAY),
        *check.checkMap(files["ecosystem"], files["quarters"], _TODAY),
    ]


def test_consistent_files_pass(check, published) -> None:
    assert _failures(check, published) == []


def test_income_missing_from_single_statement_filers_is_blocked(check, published) -> None:
    """포괄손익계산서 하나로 제출한 회사의 손익이 비어 있던 발행본."""
    files = copy.deepcopy(published)
    for index, company in enumerate(files["finance"]["companies"].values()):
        if index % 15:
            company["is"] = {key: [None] * 5 for key in company["is"]}
    failures = _failures(check, files)
    assert any("finance.json 최신 기간 매출 보유율" in f for f in failures)
    assert any("000660 2025 sales None조, 공시 97.146675조" in f for f in failures)


def test_files_that_end_before_the_latest_due_quarter_are_blocked(check, published) -> None:
    files = copy.deepcopy(published)
    files["quarters"]["periods"] = ["24Q4", "25Q1", "25Q2", "25Q3", "25Q4"]
    for node in files["ecosystem"]["nodes"]:
        node["latest"]["asOf"] = "2025Q4"
    failures = _failures(check, files)
    assert "quarters.json 마지막 분기 25Q4, 필요 26Q3" in failures
    assert "ecosystem.json 기준 분기 2025Q4, 필요 2026Q3" in failures


@pytest.mark.parametrize(
    ("field", "value", "label", "needed"),
    [("revenue", 1.5e12, "최근 12개월 매출", "95%"), ("revenueYoyPct", 10.0, "매출 증가율", "99%")],
    ids=["한 분기 매출", "다른 분기끼리 비교한 증가율"],
)
def test_values_on_another_period_basis_are_blocked(check, published, field, value, label, needed) -> None:
    """보유율은 정상이고 기간만 다른 값은 분기 파일로 다시 계산해야 드러난다."""
    files = copy.deepcopy(published)
    for node in files["ecosystem"]["nodes"]:
        node[field] = value
    assert _failures(check, files) == [f"ecosystem.json {label}이 분기 합계와 일치하는 회사 0.0%, 필요 {needed}"]


@pytest.mark.parametrize(
    ("today", "quarter", "year"),
    [
        (date(2027, 1, 1), "2026Q3", "2025"),
        (date(2027, 4, 9), "2026Q3", "2025"),
        (date(2027, 4, 10), "2026Q4", "2026"),
        (date(2027, 5, 25), "2027Q1", "2026"),
        (date(2027, 8, 24), "2027Q2", "2026"),
        (date(2027, 11, 24), "2027Q3", "2026"),
    ],
)
def test_expected_periods_follow_filing_deadlines(check, today, quarter, year) -> None:
    assert (check.expectedQuarter(today), check.expectedYear(today)) == (quarter, year)


def test_reference_amounts_outside_the_window_do_not_block(check, published) -> None:
    """대표 금액은 만료일이 아니다. 창에서 벗어난 기간은 비교하지 않는다."""
    files = copy.deepcopy(published)
    files["finance"]["years"] = ["2027", "2028", "2029", "2030", "2031"]
    files["quarters"]["periods"] = ["31Q3", "31Q4", "32Q1", "32Q2", "32Q3"]
    for node in files["ecosystem"]["nodes"]:
        node["latest"]["asOf"] = "2032Q3"
    assert _failures(check, files) == []


def test_us_amounts_rounded_to_zero_are_blocked(check) -> None:
    company = {"is": {"sales": [0.1], "net": [0.01]}, "bs": {"totals": {"totalAsset": [0.5]}}}
    companies = {f"T{i}": copy.deepcopy(company) for i in range(3_100)}
    finance = {"years": ["2025"], "companies": companies}
    assert check.checkFinanceUs(finance, _TODAY) == []
    for index in range(40):
        companies[f"T{index}"]["bs"]["totals"]["totalAsset"] = [0.0]
    assert check.checkFinanceUs(finance, _TODAY) == ["finance-us.json 총자산이 0으로 반올림된 회사 40개, 허용 31개"]


_REPORTS = {1: "11013", 2: "11012", 3: "11014", 4: "11011"}


def _filings(path: Path, rows: list[tuple]) -> Path:
    """(종목, 연도, 분기, 계정, 금액, 전년 금액) 으로 연결재무제표 parquet을 만든다. 손익은 연초부터의 누적이다."""
    import polars as pl

    balances = {"ifrs-full_Assets", "ifrs-full_Equity", "ifrs-full_EquityAttributableToOwnersOfParent"}
    records = []
    for code, year, quarter, account, amount, prior in rows:
        records.append(
            {
                "stockCode": code,
                "bsns_year": str(year),
                "reprt_nm": f"{quarter}분기",
                "reprt_code": _REPORTS[quarter],
                "fs_nm": "연결재무제표",
                "sj_div": "BS" if account in balances else "IS",
                "account_id": account,
                "thstrm_amount": str(amount),
                "thstrm_add_amount": str(amount) if quarter < 4 else None,
                "frmtrm_amount": None if prior is None else str(prior),
                "frmtrm_add_amount": None if prior is None or quarter == 4 else str(prior),
            }
        )
    pl.DataFrame(records, infer_schema_length=None).write_parquet(path)
    return path


_REVENUE, _OPERATING, _NET = "ifrs-full_Revenue", "dart_OperatingIncomeLoss", "ifrs-full_ProfitLoss"


@pytest.fixture
def restatedFilings(check, tmp_path):
    """매출과 영업이익의 전년 누적을 재작성한 회사. 사업보고서부터 재작성 기준이다(AK홀딩스)."""
    million = 10**6
    rows = [
        ("006840", 2025, 3, _REVENUE, 900 * million, None),
        ("006840", 2025, 3, _OPERATING, 90 * million, None),
        ("006840", 2025, 4, _REVENUE, 1_000 * million, None),
        ("006840", 2025, 4, _OPERATING, 80 * million, None),
        ("006840", 2026, 3, _REVENUE, 800 * million, 700 * million),
        ("006840", 2026, 3, _OPERATING, 70 * million, 50 * million),
        ("006840", 2026, 3, "ifrs-full_Equity", 500 * million, None),
    ]
    return check.readFiledAmounts(_filings(tmp_path / "finance.parquet", rows), 2023)


def _node(**changes) -> dict:
    million = 10**6
    latest = {
        "asOf": "2026Q3",
        "currency": "KRW",
        "revenue": 1_100 * million,
        "operatingIncome": 100 * million,
        "equity": 500 * million,
        **changes,
    }
    return {"id": "006840", "revenue": latest["revenue"], "roe": None, "latest": latest}


def testFilingsAcceptOneBasisAndRejectMixedBases(check, restatedFilings, capsys):
    """한 회사의 매출과 영업이익은 같은 기준의 누적을 빼야 한다."""
    check.checkFilings({"nodes": [_node()]}, restatedFilings, _TODAY)
    assert "불일치" not in capsys.readouterr().out

    failures = check.checkFilings({"nodes": [_node(operatingIncome=60 * 10**6)]}, restatedFilings, _TODAY)
    assert any("재작성 기준 혼용" in failure for failure in failures)


def testFilingsRejectRevenueOfAnotherPeriodAndWrongRoe(check, restatedFilings):
    """12개월 금액과 다른 매출, 지배주주 금액과 맞지 않는 ROE를 표시하면 발행하지 않는다."""
    stale = {**_node(), "revenue": 6 * 10**6}
    assert any("표시 매출" in f for f in check.checkFilings({"nodes": [stale]}, restatedFilings, _TODAY))

    owners = _node(netIncome=20 * 10**6, ownersNetIncome=-15 * 10**6, ownersEquity=250 * 10**6)
    assert not any(
        "roe" in f and "불일치" in f
        for f in check.checkFilings({"nodes": [{**owners, "roe": -6.0}]}, restatedFilings, _TODAY)
    )
    assert any(
        "roe" in f and "불일치" in f
        for f in check.checkFilings({"nodes": [{**owners, "roe": 4.0}]}, restatedFilings, _TODAY)
    )


def testFilingsReportOwnersIncomeThatWasNotRead(check, restatedFilings, capsys):
    """지배주주지분이 자본총계와 다른데 지배주주순이익이 없으면 목록에 기록한다."""
    check.checkFilings(
        {"nodes": [{**_node(netIncome=20 * 10**6, ownersEquity=250 * 10**6), "roe": 4.0}]}, restatedFilings, _TODAY
    )
    assert "지배주주순이익 누락: 불일치 1개 006840" in capsys.readouterr().out
