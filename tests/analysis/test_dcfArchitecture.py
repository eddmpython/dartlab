"""공시, 추정재무제표, DCF, 민감도, 보고서의 동일 조건 검산."""

from __future__ import annotations

from types import SimpleNamespace

import polars as pl
import pytest

from dartlab.analysis.financial import _forecastCalcsScenarios, _valuationDcf, companyWacc, forecastCalcs, proforma
from dartlab.analysis.financial._valuationDcf import calcDcf, calcSensitivity
from dartlab.analysis.valuation import consistency
from dartlab.analysis.valuation.consistency import calcCashFlowConsistency
from dartlab.analysis.valuation.dcf import dcfValuation, sensitivityAnalysis
from dartlab.core.utils.extract import AnnualSeries

pytestmark = pytest.mark.unit
_CAPEX = "purchase_of_property_plant_and_equipment"
_OCF = "operating_cashflow"


class _Company:
    """실제 평가 함수를 호출하는 데 필요한 재무제표와 보통주 공시만 제공한다."""

    def __init__(self, debt=0, nci=0, shares=None):
        self._cache = {}
        self.periods = ["2022", "2023", "2024", "2025"]
        self.quarters = None
        bs = {
            "shortterm_borrowings": debt,
            "longterm_borrowings": 0,
            "debentures": 0,
            "cash_and_cash_equivalents": 0,
            "current_liabilities": debt,
            "total_assets": 200,
            "total_stockholders_equity": 200 - debt,
            "total_liabilities": debt,
            "tangible_assets": 200,
            "noncontrolling_interests_equity": nci,
        }
        self.series = AnnualSeries(
            {
                "IS": {"sales": [1000] * 4, "operating_profit": [200] * 4},
                "CF": {_OCF: [180 - debt * 0.08] * 4, _CAPEX: [-20] * 4},
                "BS": {key: [value] * 4 for key, value in bs.items()},
            }
        )
        row = {"distb_stock_co": 10} if shares is None else shares
        self._report = SimpleNamespace(
            extract=lambda _: pl.DataFrame(
                [{"se": "보통주", "stlm_dt": "2025-12-31", "rcept_no": "20260301000001", **row}]
            )
        )

    def _buildFinanceSeries(self, *, freq):
        return (self.series, self.periods) if freq == "Y" else self.quarters


@pytest.fixture(autouse=True)
def _market(monkeypatch):
    monkeypatch.setattr(consistency, "loadDamodaranERP", lambda **_: {"riskFreeRate": 3.4, "marginalTaxRate": 20})
    monkeypatch.setattr(companyWacc, "resolveCompanyWacc", lambda _: {"wacc": 10.0})
    monkeypatch.setattr(_valuationDcf, "_fetchPriceContext", lambda _: None)
    monkeypatch.setattr(_forecastCalcsScenarios, "_runForecastRevenue", lambda _: None)


def _enterprise(flows, rate, growth):
    """연도별 지급액과 잔존가치를 별도 할인한다. 평가 엔진 헬퍼를 쓰지 않는다."""
    discount = 1 + rate / 100
    terminal = flows[-1] * (100 + growth) / (rate - growth)
    return sum(flow / discount**year for year, flow in enumerate(flows, 1)) + terminal / discount ** len(flows)


@pytest.mark.parametrize(("debt", "nci", "expected"), [(0, 0, 206.835208), (100, 0, 196.835208), (100, 50, 191.835208)])
def testFinancingDoesNotChangeOperatingValue(monkeypatch, debt, nci, expected):
    """이자·비지배지분을 각각 한 번만 반영한다. 지배주주 자본 행은 의도적으로 생략한다."""
    company = _Company(debt=debt, nci=nci)
    growth = SimpleNamespace(projected=[1000] * 5, growthRates=[0.0] * 5)
    monkeypatch.setattr(_forecastCalcsScenarios, "_runForecastRevenue", lambda _: growth)
    monkeypatch.setattr(_forecastCalcsScenarios, "_getSeriesAndMeta", lambda c: (c.series, None, None, None, "KRW"))
    ratios = dict(
        gross_margin=32,
        sga_ratio=10,
        dep_in_sga=False,
        depreciation_ratio=2,
        capex_to_revenue=2,
        receivables_to_revenue=0,
        inventory_to_revenue=0,
        payables_to_revenue=0,
        interest_rate_on_debt=10,
        effective_tax_rate=20,
        dividend_payout=0,
        trends={},
    )
    build = proforma.buildProforma
    monkeypatch.setattr(proforma, "buildProforma", lambda series, **kw: build(series, overrides=ratios, **kw))

    result = calcDcf(company)
    sensitivity = calcSensitivity(company)
    for year in result["basis"]["forecast"]:
        assert year["fcf"] == pytest.approx(160 - debt * 0.08)
        assert year["fcff"] == pytest.approx(160)
        assert year["fcff"] == pytest.approx(
            year["operatingIncome"] - year["operatingTax"] + year["depreciation"] + year["capex"] - year["deltaNwc"]
        )
    assert result["fcfProjections"] == pytest.approx([160] * 5)
    assert result["basis"]["flowBasis"] == "FCFF"
    assert result["enterpriseValue"] == pytest.approx(_enterprise([160] * 5, 10, 3))
    assert result["perShareValue"] == pytest.approx(expected, abs=1e-6)
    assert sensitivity["baseValue"] == result["perShareValue"] == sensitivity["grid"][12]["perShareValue"]
    assert result["basis"] == sensitivity["basis"]
    consistency = calcCashFlowConsistency(valuation=result, waccPct=10)
    assert consistency["checks"]["discountRateMatch"] is True
    mismatch = calcCashFlowConsistency(valuation=result, waccPct=11)
    assert mismatch["checks"]["discountRateMatch"] is False and mismatch["severity"] == "critical"


def testProxyCannotConfirmTheDiscountRate():
    proxy = calcDcf(_Company())
    assert calcCashFlowConsistency(valuation=proxy)["checks"]["discountRateMatch"] is None
    equity = {"primaryModel": "FCFE", "ke": 12, "discountRate": 10}
    assert calcCashFlowConsistency(valuation=equity, waccPct=10)["checks"]["discountRateMatch"] is False


_CURRENT = "ifrs-full_CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings"
_PORTION = "ifrs-full_CurrentPortionOfLongtermBorrowings"
_CASH = "ifrs-full_CashAndCashEquivalents"
_LONG = "ifrs-full_LongtermBorrowings"


def _debtCompany(rows):
    company = _Company()
    company.series.debtEvidence = {
        "2025-Q4": {
            key: {"amount": amount, "fsDiv": "CFS", "currency": "KRW", "rceptNo": "20260301000001", "period": "2025-Q4"}
            for key, amount in rows.items()
        },
    }
    return company


@pytest.mark.parametrize(
    ("amounts", "debt"),
    [
        (
            {
                _CURRENT: 40,
                _LONG: 110,
                _CASH: 380,
                "ifrs-full_CurrentLeaseLiabilities": 5,
                "ifrs-full_NoncurrentLeaseLiabilities": 18,
            },
            -207,
        ),
        (
            {
                "dart_CurrentLoansReceived": 85,
                _PORTION: 10,
                _CASH: 900,
                "ifrs-full_NoncurrentPortionOfNoncurrentBondsIssued": 2,
                "ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived": 75,
            },
            -728,
        ),
    ],
)
def testDebtUsesOneFilingAndEachObligationOnce(amounts, debt, monkeypatch):
    company = _debtCompany(amounts)
    monkeypatch.setattr(companyWacc, "resolveCompanyWacc", companyWacc._compute)
    result = calcDcf(company)
    assert result["basis"]["netDebt"] == debt
    assert result["basis"]["netDebtBasis"] == "filing"
    wacc = result["basis"]["waccEvidence"]
    assert wacc["debtSource"] == "filing"
    assert wacc["totalDebt"] == debt + amounts[_CASH]
    assert result["equityValue"] == pytest.approx(result["enterpriseValue"] - debt)
    sensitivity = calcSensitivity(company)
    assert sensitivity["baseValue"] == result["perShareValue"]
    assert sensitivity["basis"]["waccEvidence"] == wacc


def testBottomUpBetaAndBorrowingRateUseGrossDebt(monkeypatch):
    from dartlab.analysis.financial._valuationInputs import _valuationSeries
    from dartlab.synth import bottomUpBeta

    observed = {}

    def beta(**options):
        observed.update(options)
        return {"method": "bottom_up", "leveredBeta": 1.25}

    monkeypatch.setattr(bottomUpBeta, "calcBottomUpBeta", beta)
    company = _debtCompany({_CURRENT: 40, _LONG: 110, _CASH: 380})
    company.series["IS"]["interest_expense"] = [15] * 4
    series, _ = _valuationSeries(company)
    _, details = proforma.computeCompanyWacc(series, bottomUpBeta=True)
    assert observed["debtToEquity"] == pytest.approx(150 / 200)
    assert details["kd"] == pytest.approx(10)
    assert details["debt_weight"] == pytest.approx(150 / 350 * 100)


def testCapitalWeightsKeepBalanceSheetWhenNoFiling():
    _, details = proforma.computeCompanyWacc(_Company(debt=75).series)
    assert details["debtSource"] == "balanceSheet"
    assert details["total_debt"] == 75
    assert details["debt_weight"] == pytest.approx(37.5)


@pytest.mark.parametrize(
    ("field", "value"),
    [("rceptNo", "20260310000001"), ("fsDiv", "OFS"), ("amount", None), ("reason", "duplicate_account")],
)
def testAmbiguousDebtNeverFallsBackToMappedNumbers(field, value):
    company = _debtCompany({_CURRENT: 40, _LONG: 110, _CASH: 380})
    company.series.debtEvidence["2025-Q4"][_LONG][field] = value
    result = calcDcf(company)
    assert result["status"] == "partial" and result["blockedReason"]
    assert result["enterpriseValue"] > 0 and result["perShareValue"] is None


def testCurrentPortionCannotBeAddedToCombinedBorrowings():
    company = _debtCompany({_CURRENT: 40, _PORTION: 10, _LONG: 110, _CASH: 380})
    result = calcDcf(company)
    assert result["basis"]["netDebtBasis"] == "overlappingDebt"
    assert result["basis"]["netDebt"] is None and calcSensitivity(company)["baseValue"] is None


@pytest.mark.parametrize(
    "row",
    [
        {"istc_totqy": 100, "tesstk_co": 10},
        {"istc_totqy": 100, "tesstk_co": 10, "distb_stock_co": 90},
        {"distb_stock_co": 90},
    ],
)
def testOnlyOutstandingSharesAreUsed(row):
    result = calcDcf(_Company(shares=row))
    assert result["basis"]["shares"] == 90
    assert result["basis"]["sharesInput"]["rceptNo"] == "20260301000001"
    assert result["perShareValue"] == pytest.approx(result["equityValue"] / 90)


@pytest.mark.parametrize("row", [{"istc_totqy": 100}, {"istc_totqy": 100, "tesstk_co": 101}, {"distb_stock_co": 0}])
def testUncertainDenominatorRetainsOnlyTotals(row, monkeypatch):
    monkeypatch.setattr(_valuationDcf, "_fetchPriceContext", lambda _: {"marketCap": 1000, "currentPrice": 10})
    result = calcDcf(_Company(shares=row))
    assert result["status"] == "partial" and result["blockedReason"]
    assert result["equityValue"] == result["enterpriseValue"] > 0
    assert result["perShareValue"] is None


def testMissingCapexCannotUsePriorYearOrAnotherQuarter():
    company = _Company()
    company.periods[-1] = "2025Q3"
    company.series["CF"][_CAPEX][-2] = -80
    quarterly = {"IS": {"sales": [250] * 4}, "CF": {_OCF: [60] * 4, _CAPEX: [-20, -20, None, -20]}}
    company.quarters = quarterly, ["2024-Q4", "2025-Q1", "2025-Q2", "2025-Q3"]
    result = calcDcf(company)
    assert result["status"] == "unavailable"
    assert result["basis"]["baseFcf"] is None and "CAPEX" in result["blockedReason"]
    assert calcSensitivity(company)["baseValue"] is None
    company._cache.clear()
    quarterly["CF"][_CAPEX][2] = -20
    company.quarters[1][0] = "2024-Q3"
    assert calcDcf(company)["enterpriseValue"] is None


@pytest.mark.parametrize(("field", "value"), [("fsDiv", "OFS"), ("currency", "USD"), ("value", None)])
def testEvidenceCannotMixStatementsOrCurrencies(field, value):
    company = _Company()
    company.series.flowEvidence = {
        f"2025-Q{i}": {
            key: {"value": amount, "currency": "KRW", "fsDiv": "CFS", "operands": [{"rceptNo": str(i)}]}
            for key, amount in [(_OCF, 45), (_CAPEX, -5)]
        }
        for i in range(1, 5)
    }
    result = calcDcf(company)
    assert result["basis"]["baseFcf"] == 160
    assert result["basis"]["flowEvidence"]["2025-Q2"][_CAPEX]["operands"][0]["rceptNo"] == "2"
    company._cache.clear()
    company.series.flowEvidence["2025-Q2"][_CAPEX][field] = value
    assert result["basis"]["flowEvidence"]["2025-Q2"][_CAPEX]["value"] == -5
    assert calcDcf(company)["enterpriseValue"] is None


@pytest.mark.parametrize("growth", [0, 0.5, 1, 1.01])
def testPercentAndHorizonAreIdenticalInEveryCell(growth):
    company = _Company()
    company.series["IS"]["sales"] = [40000] * 4
    company.series["CF"] = {_OCF: [2000] * 4, _CAPEX: [-1000] * 4}
    request = {"wacc": 10, "terminalGrowth": growth}
    result = calcDcf(company, overrides=request, projectionYears=7)
    sensitivity = calcSensitivity(company, waccValues=[10], growthValues=[growth], projectionYears=7)
    assert result["terminalGrowth"] == result["overrideApplied"]["terminalGrowth"] == growth
    assert len(result["fcfProjections"]) == 7
    assert result["enterpriseValue"] == pytest.approx(_enterprise(result["fcfProjections"], 10, growth))
    assert sensitivity["grid"][0]["perShareValue"] == result["perShareValue"]
    if growth == 1:
        assert calcDcf(company, overrides=request)["perShareValue"] == pytest.approx(1096.829843, abs=1e-6)


@pytest.mark.parametrize("offsets", [[1, 2, 3, 4, 5], [1, 3, 4, 5], [1, 2, 2, 3, 4, 5]])
def testOffsetGapsAndZeros(monkeypatch, offsets):
    amounts = [100, 0, 200, 300, 400]
    years = [{"yearOffset": i, "fcff": amounts[i - 1]} for i in offsets]
    monkeypatch.setattr(forecastCalcs, "calcProFormaHighlights", lambda *a, **kw: {"years": years})
    result = calcDcf(_Company())
    if len(offsets) != 5:
        assert result["perShareValue"] is None and result["blockedReason"]
        return
    assert result["fcfProjections"] == amounts
    assert result["perShareValue"] == pytest.approx(434.901012, abs=1e-6)
    assert dcfValuation(_Company().series, shares=10, proformaFCF=[100, None, 200]).perShareValue is None


def testAsymmetricGridPreservesExcludedCellsAndOrder():
    company = _Company()
    rates, growths = [10, 0, 8], [3, 10, 1, 0, 8]
    grid = calcSensitivity(company, waccValues=rates, growthValues=growths)["grid"]
    assert len(grid) == 15
    for index, cell in enumerate(grid):
        row, col = divmod(index, 5)
        assert (cell["row"], cell["col"]) == (row, col)
        assert (cell["wacc"], cell["terminalGrowth"]) == (rates[row], growths[col])
        single = calcDcf(company, overrides={"wacc": rates[row], "terminalGrowth": growths[col]})
        assert cell["perShareValue"] == single["perShareValue"]
        if rates[row] <= growths[col]:
            assert cell["perShareValue"] is None and cell["blockedReason"] == single["blockedReason"]


def testFineAxesReachBothTableAndHeatmap():
    from dartlab.story.blocks import ChartBlock, TableBlock
    from dartlab.story.builders.valuation import sensitivityBlock

    result = sensitivityAnalysis(_Company().series, shares=10, waccRange=0.02, growthRange=0.02, steps=3)
    blocks = sensitivityBlock({"grid": result.grid, "baseValue": result.baseValue})
    table = next(b.df for b in blocks if isinstance(b, TableBlock))
    heatmap = next(b.spec for b in blocks if isinstance(b, ChartBlock))
    assert table.shape == (3, 4)
    assert table["WACC"].to_list() == heatmap["categories"] == ["9.98%", "10.00%", "10.02%"]
    assert len(set(heatmap["options"]["yLabels"])) == 3
    assert len({cell["perShareValue"] for cell in result.grid}) == 9
    for cell in result.grid:
        row, col = cell["row"], cell["col"]
        assert heatmap["series"][col]["data"][row] == cell["perShareValue"]
        assert table.item(row, col + 1) == f"{cell['perShareValue']:,.0f}원"
