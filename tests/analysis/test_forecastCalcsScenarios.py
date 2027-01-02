"""시나리오 결과를 회사 단위 표로 변환하는 계약. 계산하지 못한 주당 가치는 이유와 함께 비운다."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from dartlab.analysis.financial import _forecastCalcsScenarios as scenarios

pytestmark = pytest.mark.unit

_QUARTERS = [100.0] * 4 + [110.0] * 4 + [121.0] * 4


@pytest.fixture
def company(monkeypatch):
    series = {"IS": {"sales": _QUARTERS}}
    monkeypatch.setattr(scenarios, "_getSeriesAndMeta", lambda _: (series, [], "반도체", None, "KRW"))
    monkeypatch.setattr(scenarios, "_getShares", lambda _: 10)
    monkeypatch.setattr(scenarios, "_getSectorParams", lambda _: None)
    return SimpleNamespace(stockCode="000000", _cache={})


def test_simulationStartsFromTheRevenueGrowthOfFullYears(company, monkeypatch) -> None:
    projection = SimpleNamespace(revenue=532.0, operating_income=50.0, net_income=40.0, fcf=30.0)
    asked = {}

    def _simulate(_company, _name, **options):
        asked.update(options)
        return SimpleNamespace(
            baseYear="2025",
            targetYear="2026",
            proformaResults={"base": SimpleNamespace(projections=[projection], wacc=9.0)},
            quarterlyRevTargets={"base": [133.2, 132.8]},
            quarterlyOITargets={"base": [12.5]},
            dcfPerShare={"base": None},
            dcfBlockedReasons={"base": "잉여현금흐름이 0 이하입니다."},
            confidence="unavailable",
            revSeasonality=[0.25],
            oiSeasonality=[0.25],
        )

    monkeypatch.setattr("dartlab.analysis.forecast.scenarioSim.createSimulation", _simulate)
    result = scenarios.calcScenarioSimulation(company)
    assert asked == {"revenueGrowth": 10.0, "shares": 10}
    assert result["revenueGrowthCAGR"] == 10.0
    assert result["scenarios"]["base"]["revenue"] == 532.0
    assert (result["dcfPerShare"], result["confidence"]) == ({"base": None}, "unavailable")
    assert result["dcfBlockedReasons"]["base"]


def test_impactReportsEveryScenario(company, monkeypatch) -> None:
    simulated = SimpleNamespace(
        scenarioLabel="침체",
        revenueChangePct=-5.0,
        marginChangeBps=-120.0,
        revenuePath=[95.0],
        marginPath=[8.0],
        warnings=[],
    )
    monkeypatch.setattr(scenarios, "simulateAllScenarios", lambda *_, **__: {"adverse": simulated})
    result = scenarios.calcScenarioImpact(company)
    assert result["currency"] == "KRW"
    assert result["scenarios"]["adverse"]["revenueChangePct"] == -5.0


def test_impactIsEmptyWithoutSimulations(company, monkeypatch) -> None:
    monkeypatch.setattr(scenarios, "simulateAllScenarios", lambda *_, **__: {})
    assert scenarios.calcScenarioImpact(company) is None
