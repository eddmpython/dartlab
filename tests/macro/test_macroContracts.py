"""고정 입력으로 거시 지표의 시점, 경계값, 결측 처리와 자료 경로를 검증한다."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl
import pytest

pytestmark = pytest.mark.unit


def test_analyzeSummary_cleans_between_axes_without_resetting_global_cache(monkeypatch):
    from unittest.mock import Mock

    from dartlab.macro import summary
    from dartlab.macro.cycles import cycle
    from dartlab.macro.rates import rates

    cleanup = Mock()
    cache_reset = Mock()
    monkeypatch.setattr(summary, "gc", cleanup)
    monkeypatch.setattr(pl, "disable_string_cache", cache_reset, raising=False)
    first = Mock(return_value={"status": "observed"})
    monkeypatch.setattr(cycle, "analyzeCycle", first)
    monkeypatch.setattr(rates, "analyzeRates", Mock(side_effect=LookupError("missing rates")))
    with pytest.raises(LookupError, match="missing rates"):
        summary.analyzeSummary(market="KR", asOf="2024-12-31")
    first.assert_called_once_with(market="KR", asOf="2024-12-31", overrides=None)
    cleanup.collect.assert_called_once_with()
    cache_reset.assert_not_called()


@pytest.mark.parametrize(("market", "source"), [("KR", "dart"), ("US", "edgar")])
def testConfiguredScanRoot(tmp_path, monkeypatch, market, source):
    from dartlab.core import dataLoader
    from dartlab.macro.corporate import corporate

    monkeypatch.setattr(corporate, "_SCAN_CACHE", {})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(dataLoader, "_getDataRoot", lambda: tmp_path / "configured")
    root = tmp_path / "configured" / source / "scan"
    root.mkdir(parents=True)
    frame = pl.DataFrame({"stockCode": ["000001"], "period": ["2025Q4"]})
    frame.write_parquet(root / "finance.parquet")
    assert corporate._loadScanFinance(market).equals(frame)


def testLatestMonthBelowOccurrenceThreshold():
    from dartlab.macro.corporate._historicalContextBullish import bullishSignalFlags
    from dartlab.macro.corporate._historicalContextEvents import simultaneousWarningFlags

    data = {
        "hy_spread": {"2024-01": 3.0, "2024-02": 5.1, "2024-03": 3.8},
        "spread_10y2y": {"2024-01": 1.2, "2024-02": -1.0, "2024-03": 1.0},
        "vix": {"2024-01": 17.0, "2024-02": 26.0, "2024-03": 25.0},
        "cpi_yoy": {"2024-01": 1.0, "2024-03": 5.1},
    }
    bull = bullishSignalFlags(data)
    warning = simultaneousWarningFlags(data)
    assert list(bull.activeSignals) == ["HY<4%"]
    assert list(warning.activeFlags) == ["CPI>5%"]
    assert (bull.historicalOccurrences, warning.historicalOccurrences) == (1, 1)


@pytest.mark.parametrize(("market", "threshold"), [("KR", 0.0), ("US", 1.0)])
def testBacktestCannotPublishPerformanceWithoutVintage(market, threshold):
    from dartlab.macro.forecast.macroBacktest import walkForwardBacktest

    result = walkForwardBacktest(market=market, recessionThreshold=threshold)
    assert result == walkForwardBacktest()
    assert result.status == "unavailable" and result.reason
    assert not result.performanceEligible and not result.points
    assert result.precision is result.recall is None
    with pytest.raises(ValueError, match="stepMonths"):
        walkForwardBacktest(stepMonths=0, market=market, recessionThreshold=threshold)


def testLeadingClaimsPreserveMissingAndZero():
    from dartlab.macro.forecast.forecast import _leadingComponents

    assert _leadingComponents({"icsa": 100})["initial_claims"] is None
    assert _leadingComponents({"icsa": 100, "icsa_prev": 0})["initial_claims"] is None
    assert _leadingComponents({"icsa": 0, "icsa_prev": 100})["initial_claims"] == 100
    assert _leadingComponents({"icsa": 120, "icsa_prev": 100})["initial_claims"] == -20


def testFactorTransitionRespectsClippingAndCompanionShift():
    from dartlab.macro.forecast.nowcast import _factorTransition

    initial = np.array([[1.0], [2.0], [4.0], [8.0]])
    transition, variance = _factorTransition(initial, 1, 1)
    assert transition[0, 0] == pytest.approx(0.95)
    assert variance == pytest.approx(np.var([1.05, 2.1, 4.2]) + 1e-6)
    companion, _ = _factorTransition(initial, 1, 2)
    np.testing.assert_allclose(companion[1], [1.0, 0.0])


def testScenarioCatalogMatchingAndExports(monkeypatch):
    from dartlab.macro import scenarios
    from dartlab.macro.scenarios import presets

    assert all(callable(getattr(scenarios, key)) for key in scenarios.__all__)
    item = {"description": "fixture", "type": "category", "moderate": {"vix": 18}}
    monkeypatch.setattr(presets, "MODERN_RISK_SCENARIOS", {"fixtureModern": item})
    monkeypatch.setattr(presets, "STRUCTURAL_SCENARIOS", {"fixtureStructural": item})
    monkeypatch.setattr(presets, "TYPED_SCENARIOS", {"fixtureTyped": item})
    monkeypatch.setattr(presets, "KR_SCENARIOS", {"fixtureKr": item})
    assert presets.getScenario("fixtureModern")["type"] == "category"
    assert presets.getScenario("fixtureStructural")["type"] == "category"
    assert presets.getScenario("fixtureTyped")["type"] == "fixtureTyped"
    assert presets.getScenario("fixtureKr")["type"] == "fixtureKr"
    assert presets.getScenario("fixtureKr", severity="severe") is None


def testTransmissionWithoutObservationsHasNoClaim():
    from dartlab.macro.transmission._product import buildTransmissionProduct

    product = buildTransmissionProduct(
        {
            "market": "KR",
            "stockCode": "000001",
            "drivers": None,
            "edges": None,
            "regimeEvidence": [],
            "asOf": "2025-01-01",
        }
    )
    assert product["status"] == "blocked"
    assert product["claims"] == []
    assert product["payload"]["edgeCount"] == 0
    assert product["gaps"][0]["id"] == "macro.transmission.coverage"
