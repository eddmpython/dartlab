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
