"""시장 데이터의 결측값과 수익률 계산 계약을 검증한다."""

import numpy as np
import polars as pl
import pytest

from dartlab.quant.alphas import qFactor
from dartlab.quant.portfolio.meanCVaR import optimizeMeanCVaR
from dartlab.quant.screen import axTechnical
from dartlab.quant.screen._dataAccessOhlcv import extractSignalSeries
from dartlab.quant.screen._dataAccessScan import stockPercentile
from dartlab.quant.signal import _analyzerCategories, flow
from dartlab.quant.strategy._metricsOverfitting import cpcvSplits

pytestmark = pytest.mark.unit


def test_q_factor_pairs_only_observed_inputs_and_preserves_zero(monkeypatch):
    frame = pl.DataFrame({"bsns_year": ["2024"] * 1000, "stockCode": [str(i) for i in range(1000)]})
    monkeypatch.setattr(qFactor, "loadScanParquet", lambda *args: frame.lazy())
    monkeypatch.setattr(qFactor, "extractAnnualConsolidated", lambda lf: lf)
    metrics = {str(i): {"roe": float(i), "assetGrowth": float(-i)} for i in range(50)}
    metrics["partial"] = {"roe": 99.0, "assetGrowth": None}
    metrics["absent"] = {"assetGrowth": -99.0}
    monkeypatch.setattr(qFactor, "_buildUniverseMetrics", lambda market, year: metrics)
    result = qFactor.calcQFactor()
    assert result is not None
    assert result["universe"] == 50
    assert result["components"]["0"]["roe"] == 0.0
    assert result["components"]["49"]["assetGrowth"] == -49.0
    assert result["topQ"][0][0] == "49"
    metrics["0"]["roe"] = None
    assert qFactor.calcQFactor() is None


def test_cvar_optimizes_tail_and_reports_realized_return():
    losses = np.tile([-0.2, 0.01, 0.01, 0.01, 0.01], 10)
    returns = np.column_stack((losses, np.zeros_like(losses)))
    result = optimizeMeanCVaR(returns, alpha=0.1, maxWeight=1.0)
    weights = result["weights"]
    assert weights.sum() == pytest.approx(1)
    assert 0 <= weights[0] < 0.5
    portfolio = returns @ weights
    tail = portfolio[portfolio <= np.quantile(portfolio, 0.1)]
    assert result["cvar"] == pytest.approx(tail.mean(), abs=1e-6)


def test_missing_ohlcv_returns_error_before_indicators(monkeypatch):
    monkeypatch.setattr(axTechnical, "fetchOhlcv", lambda *args, **kwargs: None)
    assert "error" in axTechnical.calcIndicators("005930")
    assert "error" in axTechnical.calcVerdict("005930")


def test_signal_series_preserves_vector_and_missing_input():
    def spread(close, low):
        return close - low

    assert extractSignalSeries({}, spread) == {}
    signal = extractSignalSeries({"close": np.array([10.0, 13.0]), "low": np.array([9.0, 11.0])}, spread)
    np.testing.assert_array_equal(signal["spread"], [1, 2])


def test_percentile_preserves_actual_zero_and_nullable_rank():
    lf = pl.DataFrame({"stockCode": ["a", "b", "c"], "roe": [-0.2, 0.0, 0.4]}).lazy()
    value, rank = stockPercentile(lf, "b", "roe")
    assert value == 0
    assert rank == pytest.approx(0.3333)
    assert stockPercentile(lf, "d", "roe") == (None, None)


def test_category_detector_receives_prices_and_dates(monkeypatch):
    from dartlab.quant.regime import chartPatterns, pattern

    seen = []

    def detected(pivots, prices, dates):
        seen.append((pivots, prices.tolist(), dates))
        return object()

    monkeypatch.setattr(pattern, "_findPivots", lambda high, low, threshold: [{"idx": 1}])
    monkeypatch.setattr(chartPatterns, "detectDoubleBottom", detected)
    frame = pl.DataFrame(
        {"high": [13.0, 14.0], "low": [8.0, 9.0], "close": [10.0, 11.0], "date": ["2025-01-02", "2025-01-03"]}
    )
    result = _analyzerCategories._categoryPattern(frame)
    assert seen == [([{"idx": 1}], [10.0, 11.0], ["2025-01-02", "2025-01-03"])]
    assert result["score"] >= 65


def test_flow_direction_and_purged_splits():
    report = flow._analyzeInvestor(np.array([3.0, -1.0, -2.0, -3.0]), "기관")
    assert report["trend"] == "매도 우위"
    assert report["streak"] == -3
    splits = list(cpcvSplits(60, nSplits=4, nTest=2, embargo=1))
    assert len(splits) == 6
    assert all(not np.intersect1d(train, test).size for train, test in splits)
