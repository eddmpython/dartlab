"""벤치마크 수익률, 패턴, 공시 조회의 공개 계약을 검증한다."""

from datetime import date

import numpy as np
import polars as pl
import pytest

from dartlab.quant.regime import _chartPatternsExtreme as patterns
from dartlab.quant.screen import _dataAccessScan as scan
from dartlab.quant.screen._dataAccessOhlcv import tomMask
from dartlab.synth import benchmarkData

pytestmark = pytest.mark.unit


def test_benchmark_period_window_and_missing_history(monkeypatch):
    frame = pl.DataFrame({"date": [str(i) for i in range(22)], "close": list(range(100, 122))})

    def fetch(code, **kwargs):
        assert kwargs["returnMeta"] and kwargs["includeStackDetail"]
        return frame, {"market": "KR"}

    monkeypatch.setattr(benchmarkData, "fetchBenchmarkOhlcv", fetch)
    snapshot = benchmarkData.benchmarkSnapshot("005930")
    assert snapshot["return1m"] == 21.0
    assert snapshot["return3m"] is None
    assert benchmarkData.calcBenchmark("005930") == snapshot


def test_rounded_and_triple_patterns_are_directional():
    dates = list(range(60))
    parabola = np.linspace(-1, 1, 60) ** 2
    bottom = patterns.detectRoundingBottom(100 + parabola, dates)
    top = patterns.detectRoundingTop(100 - parabola, dates)
    assert (bottom.direction, top.direction) == ("bullish", "bearish")
    assert bottom.confidence == top.confidence == 1.0
    pivots = [
        {"idx": i, "type": "low" if i % 2 == 0 else "high", "price": v} for i, v in enumerate([10, 12, 10, 12, 10, 12])
    ]
    assert patterns.detectTripleBottom(pivots, np.array([13]), dates).targetPrice == 14
    assert patterns.detectTripleTop(pivots, np.array([9]), dates).targetPrice == 8


def test_month_boundary_mask():
    dates = [date(2025, 2, d) for d in (3, 4, 24, 25)]
    assert tomMask(dates).tolist() == [True, False, False, True]


def test_filing_filters_and_lookback(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "_scanDataRoot", lambda: tmp_path)
    parquet = tmp_path / "dart" / "scan"
    filings = tmp_path / "dart" / "allFilings"
    parquet.mkdir(parents=True)
    filings.mkdir(parents=True)
    frame = pl.DataFrame({"stockCode": ["005930", "000660"], "change": [1, 2]})
    frame.write_parquet(parquet / "changes.parquet")
    frame.write_parquet(filings / "2024.parquet")
    frame.rename({"stockCode": "stock_code"}).write_parquet(filings / "2025.parquet")
    assert scan.loadChangesForStock("005930")["change"].to_list() == [1]
    assert scan.loadAllfilingsForStock("000660", lookback=1)["change"].to_list() == [2]
    assert scan.loadAllfilingsForStock("000000") is None
