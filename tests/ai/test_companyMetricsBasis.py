"""companyMetrics 는 Company.panel("ratios") 와 같은 값과 기준 기간을 제공한다."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from dartlab.ai.tools.companyMetrics import companyMetrics
from dartlab.core.ratios import calcRatios

pytestmark = pytest.mark.unit

_OWNERS = "net_incomenet_loss_for_the_year_attributable_toowners_of_parent_equity"
_SERIES = {
    "IS": {
        "sales": [100.0, 100.0, 100.0, 100.0, 300.0],
        "operating_profit": [10.0, 10.0, 10.0, 10.0, 60.0],
        "net_profit": [8.0, 8.0, 8.0, 8.0, 50.0],
        _OWNERS: [6.0, 6.0, 6.0, 6.0, 40.0],
    },
    "BS": {
        "total_assets": [900.0] * 4 + [1000.0],
        "total_liabilities": [500.0] * 4 + [600.0],
        "total_stockholders_equity": [400.0] * 5,
        "owners_of_parent_equity": [290.0] * 5,
    },
    "CF": {},
}


def _company():
    ratios = calcRatios(_SERIES, annual=False)
    return SimpleNamespace(
        _finance=SimpleNamespace(ratios=ratios),
        _buildFinanceSeries=lambda *, freq: (_SERIES, ["2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3"]),
    )


def test_metrics_are_trailing_twelve_months_from_ratio_result() -> None:
    company = _company()
    ratios = company._finance.ratios
    metrics = companyMetrics(company)

    assert metrics["revenue"] == ratios.revenueTTM == 600.0
    assert metrics["netIncome"] == ratios.netIncomeTTM == 74.0
    assert metrics["ownersNetIncome"] == 58.0
    assert metrics["roe"] == ratios.roe == 20.0
    assert metrics["debtRatio"] == ratios.debtRatio == 150.0


def test_metrics_state_their_period() -> None:
    metrics = companyMetrics(_company())

    assert metrics["sourcePeriods"] == {"IS": "2026Q3", "BS": "2026Q3"}
    assert metrics["periodBasis"] == {"IS": "2026Q3까지 12개월 금액", "BS": "2026Q3 말 잔액"}


def test_company_without_finance_has_empty_values() -> None:
    metrics = companyMetrics(SimpleNamespace(_finance=SimpleNamespace(ratios=None)))

    assert metrics["roe"] is None and metrics["revenue"] is None
    assert metrics["sourcePeriods"] == {"IS": None, "BS": None}
