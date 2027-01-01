"""인건비율은 급여와 매출을 같은 12개월로 환산해 비교한다."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.scan.workforce import scanner

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(("quarter", "expected"), [("1분기", 400.0), ("2분기", 200.0), ("4분기", 100.0)])
def testPayrollIsAnnualized(monkeypatch, quarter: str, expected: float) -> None:
    """반기보고서의 연간 급여 총액은 6개월 누적이다."""
    frame = pl.DataFrame(
        {
            "stockCode": ["A"],
            "year": ["2026"],
            "quarter": [quarter],
            "sm": ["10"],
            "jan_salary_am": ["10"],
            "fyer_salary_totamt": ["100"],
        }
    )
    monkeypatch.setattr(scanner, "scanParquets", lambda *_args: frame)
    monkeypatch.setattr(scanner, "findLatestYear", lambda *_args: "2026")

    assert scanner.scanTotalPayroll() == {"A": expected}


def testRevenuePerEmployeeUsesTheSharedRevenue(monkeypatch) -> None:
    monkeypatch.setattr(scanner, "scanEmployee", lambda: {"A": {"직원수": 10}, "B": {"직원수": 0}, "C": {"직원수": 5}})
    monkeypatch.setattr(scanner, "scanFinanceParquets", lambda *_args: {"A": 50e8, "B": 10e8})

    assert scanner.scanRevenuePerEmployee() == {"A": 5.0}
