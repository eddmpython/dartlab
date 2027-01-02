"""회사의 비율 시계열에서 연도별 ROE 를 읽는 계약."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from dartlab.analysis.financial.companyContext import annualReturnOnEquity

pytestmark = pytest.mark.unit


def _company(periods: list[str], roe: list[float | None]):
    return SimpleNamespace(_finance=SimpleNamespace(ratioSeries=({"RATIO": {"roe": roe}}, periods)))


def test_annualRoeIsTheYearEndValue() -> None:
    company = _company(["2024Q4", "2025Q3", "2025Q4", "2026Q3"], [10.0, 11.0, 12.0, 13.0])
    assert annualReturnOnEquity(company) == {"2024": 10.0, "2025": 12.0}


def test_annualRoeAcceptsYearLabelsAndMissingSeries() -> None:
    assert annualReturnOnEquity(_company(["2024", "2025"], [10.0, None])) == {"2024": 10.0, "2025": None}
    assert annualReturnOnEquity(SimpleNamespace()) == {}
