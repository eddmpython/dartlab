"""평가 입력의 관측 여부, 공시 기간 및 관계사 경계를 검증한다."""

from types import SimpleNamespace

import polars as pl
import pytest

from dartlab.analysis.financial import _signalsCorporate, _valuationOther, cashflow, governance
from dartlab.analysis.financial._multipleHistory import _ttm
from dartlab.analysis.forecast._revenueForecastSegments import _computeBacklogSignal
from dartlab.analysis.forecast.calibrator import calibrateScenarios
from dartlab.analysis.valuation import fitness, synthesizer
from dartlab.core.types import MarketSnapshot
from dartlab.gather.types import ConsensusData
from dartlab.scan import network
from dartlab.scan.companyData import COMPANY_DATA
from dartlab.scan.financial import growth

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("group,expected", [("SEMICONDUCTOR", "반도체"), ("BANK", "금융/은행"), ("UNKNOWN", None)])
def testSectorKeyAcrossAnalysisInputs(group, expected):
    from dartlab.analysis.financial import (
        _companyLookup,
        _forecastCalcsInputs,
        _signalsMacroSensitivity,
        _valuationInputs,
        valuation,
    )

    company = SimpleNamespace(
        sector=SimpleNamespace(industryGroup=SimpleNamespace(name=group)),
        _buildFinanceSeries=lambda freq: {},
    )
    assert valuation._IG_TO_SECTOR_KEY.get(group) == expected
    assert _companyLookup._getSectorKey(company) == expected
    assert _forecastCalcsInputs._getSeriesAndMeta(company)[2] == expected
    assert _signalsMacroSensitivity._getSectorKey(company) == expected
    assert _valuationInputs._resolveSectorKey(company) == expected


def test_missing_target_price_skips_pricing_only():
    snapshot = MarketSnapshot(consensus=ConsensusData(analyst_count=2, target_price=None))
    base = {"baseline": 0.5, "optimistic": 0.25, "pessimistic": 0.25}
    probabilities, reasons = calibrateScenarios(base, 100, snapshot)
    assert probabilities == base
    assert not reasons
    weights = {"consensus": 0.35, "dcf": 0.65}
    methods = []
    assert synthesizer._extractConsensus(snapshot, weights, methods, [], []) is None
    assert not methods
    assert weights == {"dcf": 1.0}


def test_fitness_reads_cash_flows_and_persistence(monkeypatch):
    observed = []

    def cashHistory(company, *, basePeriod):
        observed.append(basePeriod)
        return {"history": [{"fcf": value} for value in (10, 11, 12)]}

    monkeypatch.setattr(cashflow, "calcCashFlowOverview", cashHistory)
    monkeypatch.setattr(_valuationOther, "calcResidualIncome", lambda *args, **kwargs: {"omega": 0.75})
    assert fitness._dcfFitness(object(), "2024Q3")["fitness"] == 0.9
    assert fitness._rimFitness(object(), "2024Q3")["fitness"] == 0.8
    assert observed == ["2024Q3"]


def test_growth_provider_uses_listed_outgoing_edges(monkeypatch):
    edges = pl.DataFrame(
        {
            "from_code": ["005930", "005930", "005930", "000001"],
            "to_code": ["000001", "000002", "005930", "000003"],
            "to_name": ["A", "B", "C", "D"],
            "is_listed": [True, False, True, True],
        }
    )
    frame = pl.DataFrame(
        {"stockCode": ["000001", "000002", "005930", "000003"], "revenueCagr": [-15.0, 80.0, 90.0, 10.0]}
    )
    monkeypatch.setattr(growth, "scanGrowth", lambda *, verbose: frame)
    monkeypatch.setattr(governance, "_loadRelatedPartyTx", lambda company: None)
    monkeypatch.setattr(network, "scanInvested", lambda: pytest.fail("저장된 출자 엣지를 다시 조회함"))
    monkeypatch.setattr(_signalsCorporate, "getScanAccess", lambda: COMPANY_DATA)
    company = SimpleNamespace(stockCode="005930", currency="KRW", _cache={"_network_data": {"invest_edges": edges}})
    signal = _signalsCorporate.calcSupplyChainSignal(company)
    assert signal is not None
    assert signal["nLinkedListed"] == 1
    assert signal["linkedCompanies"][0]["code"] == "000001"
    assert signal["networkMomentum"] == -0.5
    assert signal["supplyChainRisk"] == "high"


def test_uncached_investments_only_load_investment_edges(monkeypatch):
    raw = pl.DataFrame(
        {
            "stockCode": ["005930", "005930", "005930"],
            "year": ["2024", "2024", "2024"],
            "inv_prm": ["A", "A", "B"],
            "invstmnt_purps": ["투자"] * 3,
            "trmend_blce_qota_rt": ["20", "25", "10"],
            "trmend_blce_acntbk_amount": ["10", "11", "12"],
        }
    )
    monkeypatch.setattr(network, "scanInvested", lambda: raw)
    monkeypatch.setattr(network, "loadListing", lambda: ({"A": "000001"}, {"005930": "삼성전자"}, set(), {}))
    monkeypatch.setattr(governance, "_loadRelatedPartyTx", lambda company: None)
    access = COMPANY_DATA._replace(graph=lambda: pytest.fail("출자만 조회할 때 전체 그래프 생성 금지"))
    monkeypatch.setattr(_signalsCorporate, "getScanAccess", lambda: access)
    company = SimpleNamespace(stockCode="005930", currency="KRW", _cache={})
    assert _signalsCorporate._getLinkedCompanies(company, "005930") == [
        {"code": "000001", "name": "A", "relationship": "투자"},
    ]


def test_four_consecutive_quarters_are_required():
    values = [1.0, 2.0, 3.0, 4.0]
    assert _ttm(values, 3, ["2024Q4", "2025Q1", "2025Q2", "2025Q3"]) == 10.0
    assert _ttm(values, 3, ["2024Q4", "2025Q1", "2025Q1", "2025Q3"]) is None
    assert _ttm(values, 4) is None


def test_backlog_uses_numeric_rows_and_overlapping_periods():
    orders = pl.DataFrame({"label": ["A", "B"], "2025": [-20.0, 10.0], "2024": [None, 10.0]})
    sales = pl.DataFrame({"label": ["A", "B"], "2025": [5.0, 5.0], "2024": [5.0, 5.0]})
    signal = _computeBacklogSignal(orders, sales, sectorKey="조선")
    assert signal is not None
    assert signal.backlogRevenueRatio == pytest.approx(3.0)
    assert signal.brRatioTrend == "increasing"
    assert signal.impliedRevenueGrowth == pytest.approx(200.0)
    assert _computeBacklogSignal(orders, sales.clear()) is None
