"""분석 원자료 조회의 호출 수, 출처와 반환 길이 계약."""

from contextlib import nullcontext

import httpx
import pytest

from dartlab.core.protocols import AnalysisInputs
from dartlab.gather.analysisInputs import AnalysisInputReader

pytestmark = pytest.mark.unit


@pytest.fixture
def reader() -> AnalysisInputs:
    result = AnalysisInputReader()
    assert isinstance(result, AnalysisInputs)
    return result


@pytest.mark.parametrize(("limit", "start"), [(None, 0), (2, 1), (0, 3), (-1, 3)])
def testHistoryPairUsesSingleClientAndRecentRows(reader, monkeypatch, limit, start):
    from dartlab.gather.domains import naver

    client = object()
    calls = []

    async def _history(symbol, connection, *, market):
        calls.append((symbol, connection, market))
        return [{"ticker": symbol, "day": day} for day in range(3)]

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: nullcontext(client))
    monkeypatch.setattr(naver, "fetchHistory", _history)
    stock, index = reader.fetchHistoryPair("000001", "KOSPI", limit=limit)
    assert calls == [("000001", client, "KR"), ("KOSPI", client, "KR")]
    assert stock == [{"ticker": "000001", "day": day} for day in range(start, 3)]
    assert index == [{"ticker": "KOSPI", "day": day} for day in range(start, 3)]


def testIndicatorGroupsSeparateDomesticMappingFromDollarBenchmark(reader, monkeypatch):
    from dartlab.gather.mapping import exogenousAxes

    calls = []

    def _mapped(**kwargs):
        calls.append(kwargs)
        return [exogenousAxes.COPPER, exogenousAxes.ALUMINUM]

    monkeypatch.setattr(exogenousAxes, "getExogenousIndicators", _mapped)
    industry, comparison = reader.fetchIndicatorGroups("USD", stockCode="US", limit=2)
    assert industry == [] and calls == []
    assert [(i.seriesId, i.source) for i in comparison] == [("FEDFUNDS", "fred"), ("DTWEXBGS", "fred")]
    industry, comparison = reader.fetchIndicatorGroups("KRW", industry="제조", product="전선", limit=1)
    assert calls == [{"stockCode": None, "industry": "제조", "product": "전선"}]
    assert industry == [exogenousAxes.COPPER]
    assert [(i.seriesId, i.source) for i in comparison] == [("BASE_RATE", "ecos")]


def testMacroCandidatesRequireCustomsOptInAndFilterOtherSources(reader, monkeypatch):
    from dartlab.gather.mapping import exogenousAxes, productIndicators

    calls = []

    def _products(code):
        calls.append(code)
        return [
            {"seriesId": "IPI", "source": "ecos"},
            {"seriesId": "HS1", "source": "customs"},
            {"seriesId": "HS2", "source": "customs"},
        ]

    mapped = [("IPI", "ecos"), ("INDPRO", "fred")]
    monkeypatch.setattr(exogenousAxes, "getExogenousSeriesIds", lambda *, stockCode: mapped)
    monkeypatch.setattr(productIndicators, "getProductIndicators", _products)
    assert reader.fetchMacroCandidates("000001", includeCustoms=False) == (mapped, [])
    assert reader.fetchMacroCandidates(None, includeCustoms=True) == (mapped, [])
    assert calls == []
    assert reader.fetchMacroCandidates("000001", includeCustoms=True, limit=1) == (mapped[:1], [("HS1", "customs")])
    assert calls == ["000001"]
