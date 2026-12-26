"""분석 엔진의 공통 자료 조회와 기존 호출 호환성."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import polars as pl
import pytest

from dartlab.core.di import getAnalysisInputs, getQuantAccessor

pytestmark = pytest.mark.unit


def test_quote_cache_never_replaces_history(monkeypatch):
    from dartlab.gather.sources import price
    from dartlab.quant.screen._extendedCache import _fetchOhlcv

    cached = SimpleNamespace(current=100)
    history = pl.DataFrame({"close": [90]})
    calls = []

    def fetch(code, market):
        calls.append((code, market))
        return history

    monkeypatch.setattr(price, "_freshMarketQuote", lambda *_: cached)
    monkeypatch.setattr(getQuantAccessor(), "fetchOhlcv", fetch)
    inputs = getAnalysisInputs()
    assert inputs.fetchMarketQuote("005930", market="KR", timeout=1) is cached
    assert inputs.fetchMarketQuote("005930", market="KR", limit=0) is None
    company = SimpleNamespace(stockCode="005930", currency="KRW", _cache={})
    assert _fetchOhlcv(company) is history
    assert _fetchOhlcv(company) is history
    assert calls == [("005930", "KR")]


def test_krx_universe_preserves_price_basis_and_asof(monkeypatch):
    from dartlab.gather.bulkData import hfBulk

    seen = []
    rows = pl.DataFrame({"MKTCAP": [1, 2]})

    def load(**query):
        seen.append(query)
        return rows

    monkeypatch.setattr(hfBulk, "loadFiltered", load)
    reader = getQuantAccessor()
    assert reader.fetchUniverseBulk([], columns=["MKTCAP"]) is None
    assert not seen
    assert reader.fetchUniverseBulk(["005930"], columns=["MKTCAP"]) is rows
    assert seen[-1]["stockCodes"] == ["005930"]
    assert seen[-1]["adjustment"] == "split"
    assert reader.fetchUniverseBulk(year=2024, adjustment="raw", asof="2024-12-25") is rows
    assert seen[-1]["stockCodes"] is None
    assert seen[-1]["year"] == 2024
    assert seen[-1]["adjustment"] == "raw"
    assert seen[-1]["asof"] == "2024-12-25"


def test_news_archive_cuts_files_and_availability_at_asof(monkeypatch):
    from dartlab.gather.bulkData import newsHeadlines

    calls = []

    def load(start, end, market, *, asof):
        calls.append((start, end, market, asof))
        return pl.DataFrame()

    monkeypatch.setattr(newsHeadlines, "loadNewsArchive", load)
    getAnalysisInputs().fetchNewsArchive("2024-01-01", "2024-12-31", "KR", asof="2024-09-30")
    assert calls == [("2024-01-01", "2024-09-30", "KR", "2024-09-30")]


def test_macro_pair_only_materializes_on_request(monkeypatch):
    from dartlab.gather.bulkData import macroHf
    from dartlab.gather.transforms import macro

    reads = []
    monkeypatch.setattr(macro, "loadMacroParquet", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        macroHf, "fetchSeries", lambda source, sid: reads.append((source, sid)) or pl.DataFrame({"value": [1]})
    )
    monkeypatch.setattr(macro, "enrichAndCache", lambda sid, frame, *, source: frame)
    monkeypatch.setattr(
        macro, "alignToFinancialPeriods", lambda frame, cols: pl.DataFrame({"value": [float(c[:4]) for c in cols]})
    )
    reader = getAnalysisInputs()
    periods = ["2025Q4", "2024Q2"]
    assert reader.fetchMacroPair("IPI", "ecos", periods, materialize=False) is None
    assert not reads
    assert reader.fetchMacroPair("IPI", "ecos", periods, materialize=True) == ([2025.0, 2024.0], [2024.0, 2023.0])
    assert reads == [("ecos", "IPI")]


def test_fx_quote_unit_and_date_order(monkeypatch):
    from dartlab.core import dataLoader
    from dartlab.gather.ecos import catalog

    monkeypatch.setattr(catalog, "fxSeries", lambda: {"JPY": ("yen", 100)})
    observations = pl.DataFrame(
        {"seriesId": ["yen", "yen"], "date": [date(2024, 1, 2), date(2024, 1, 1)], "value": [920, 910]}
    )
    monkeypatch.setattr(dataLoader, "loadData", lambda *_a, **_kw: observations)
    assert getAnalysisInputs().fetchFxHistory() == {"JPY": ([date(2024, 1, 1), date(2024, 1, 2)], [9.1, 9.2])}


def test_source_error_identity_and_grouping():
    from dartlab.core import sourceErrors
    from dartlab.gather import types

    assert types.GatherError is sourceErrors.GatherError
    assert types.SourceUnavailableError is sourceErrors.SourceUnavailableError
    assert types.SourceAttemptsExhaustedError is sourceErrors.SourceAttemptsExhaustedError
    assert types.isOptionalSourceError is sourceErrors.isOptionalSourceError
    assert sourceErrors.isOptionalSourceError(types.SourceAttemptsExhaustedError("feed", [("first", OSError())]))
    mixed = types.SourceAttemptsExhaustedError("feed", [("first", OSError()), ("second", ValueError())])
    assert not sourceErrors.isOptionalSourceError(mixed)
