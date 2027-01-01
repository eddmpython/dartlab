"""dartlab.gather.domains.yahooChart mirror 슬롯 — smoke import (P-G7.2).

룰 7 (src↔tests 1:1 mirror) 만족용 placeholder. 본격 단위 테스트는 후속.
"""

from __future__ import annotations

import asyncio
import importlib

import pytest

pytestmark = pytest.mark.unit


def test_smoke_import() -> None:
    """``dartlab.gather.domains.yahooChart`` 모듈 import 가능 — 모듈 구조 회귀 차단."""
    importlib.import_module("dartlab.gather.domains.yahooChart")


def test_fetch_history_network_failure_preserves_cause() -> None:
    """Yahoo 요청 장애를 빈 이력으로 바꾸지 않는다."""
    from dartlab.gather.domains import yahooChart
    from dartlab.gather.types import SourceUnavailableError

    class FailingClient:
        async def get(self, *args, **kwargs):
            raise SourceUnavailableError("network down")

    with pytest.raises(SourceUnavailableError) as excInfo:
        asyncio.run(yahooChart.fetchHistory("AAPL", FailingClient()))

    assert isinstance(excInfo.value.__cause__, SourceUnavailableError)


def test_fetch_history_valid_empty_result_returns_empty() -> None:
    """유효한 Yahoo chart result 빈 배열은 정상 무데이터다."""
    from dartlab.gather.domains import yahooChart

    class EmptyResponse:
        def json(self):
            return {"chart": {"result": [], "error": None}}

    class EmptyClient:
        async def get(self, *args, **kwargs):
            return EmptyResponse()

    assert asyncio.run(yahooChart.fetchHistory("AAPL", EmptyClient())) == []


def test_fetch_history_malformed_quote_raises() -> None:
    """timestamp가 있는데 quote schema가 없으면 source 오류다."""
    from dartlab.gather.domains import yahooChart
    from dartlab.gather.types import SourceUnavailableError

    class BadResponse:
        def json(self):
            return {
                "chart": {
                    "result": [{"timestamp": [1], "indicators": {"quote": [{}]}}],
                    "error": None,
                }
            }

    class BadClient:
        async def get(self, *args, **kwargs):
            return BadResponse()

    with pytest.raises(SourceUnavailableError, match="필수 series"):
        asyncio.run(yahooChart.fetchHistory("AAPL", BadClient()))


def testHistoryAdjustsWholeCandle() -> None:
    """종가만 배당을 반영하면 종가가 저가보다 낮은 봉이 된다. 종가 100달러가 배당 조정으로 80달러가 된 날이다."""
    from dartlab.gather.domains import yahooChart

    class Client:
        async def get(self, *_args, **_kwargs):
            quote = {"open": [99.0], "high": [102.0], "low": [98.0], "close": [100.0], "volume": [5]}
            indicators = {"quote": [quote], "adjclose": [{"adjclose": [80.0]}]}

            class Reply:
                def json(self):
                    return {"chart": {"result": [{"timestamp": [1420209000], "indicators": indicators}], "error": None}}

            return Reply()

    (row,) = asyncio.run(yahooChart.fetchHistory("MSFT", Client()))
    assert (row["open"], row["high"], row["low"], row["close"]) == (79.2, 81.6, 78.4, 80.0)
    assert row["date"] == "2015-01-02" and row["volume"] == 5


def test_fetch_price_network_failure_preserves_cause() -> None:
    """Yahoo price 요청 장애 원인이 fallback caller까지 전달된다."""
    from dartlab.gather.domains import yahooChart
    from dartlab.gather.types import SourceUnavailableError

    class FailingClient:
        async def get(self, *args, **kwargs):
            raise SourceUnavailableError("network down")

    with pytest.raises(SourceUnavailableError) as excInfo:
        asyncio.run(yahooChart.fetchPrice("AAPL", FailingClient()))

    assert isinstance(excInfo.value.__cause__, SourceUnavailableError)


def test_fetch_price_malformed_meta_raises() -> None:
    """Yahoo price meta 숫자 손상을 정상 무데이터로 바꾸지 않는다."""
    from dartlab.gather.domains import yahooChart
    from dartlab.gather.types import SourceUnavailableError

    class BadResponse:
        def json(self):
            return {
                "chart": {
                    "result": [{"meta": {"regularMarketPrice": "broken"}}],
                    "error": None,
                }
            }

    class BadClient:
        async def get(self, *args, **kwargs):
            return BadResponse()

    with pytest.raises(SourceUnavailableError, match="regularMarketPrice"):
        asyncio.run(yahooChart.fetchPrice("AAPL", BadClient()))
