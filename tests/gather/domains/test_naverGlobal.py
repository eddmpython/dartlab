"""dartlab.gather.domains.naverGlobal mirror 슬롯 — smoke import (P-G7.2).

룰 7 (src↔tests 1:1 mirror) 만족용 placeholder. 본격 단위 테스트는 후속.
"""

from __future__ import annotations

import asyncio
import importlib

import pytest

pytestmark = pytest.mark.unit


def test_smoke_import() -> None:
    """``dartlab.gather.domains.naverGlobal`` 모듈 import 가능 — 모듈 구조 회귀 차단."""
    importlib.import_module("dartlab.gather.domains.naverGlobal")


class _ChartClient:
    """일봉 기간 조회와 월봉 조회에 실제 응답 형식으로 답한다. 종목은 days 의 코드만 존재한다."""

    def __init__(self, days: dict[str, list[str]], error: Exception | None = None) -> None:
        self.days = days
        self.error = error
        self.urls: list[str] = []

    async def get(self, url, **_kwargs):
        self.urls.append(url)
        if self.error:
            raise self.error
        code = url.split("/item/")[-1].split("/")[0].split("?")[0]
        bars = [_bar(day) for day in self.days.get(code, [])]
        if "periodType=" in url:  # 월봉은 110개가 한도다
            return _Reply({"priceInfos": [_bar(f"{2018 + n // 12}{n % 12 + 1:02d}28") for n in range(110)]})
        return _Reply(bars)


class _Reply:
    def __init__(self, payload) -> None:
        self.payload = payload

    def json(self):
        return self.payload


def _bar(day: str) -> dict:
    return {
        "localDate": day,
        "openPrice": 100.0,
        "highPrice": 110.0,
        "lowPrice": 90.0,
        "closePrice": 105.0,
        "accumulatedTradingVolume": 1000,
    }


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """호출 간격을 없애고 확인된 코드를 비운다."""
    from dartlab.gather.domains import naverGlobal

    async def noThrottle():
        return None

    monkeypatch.setattr(naverGlobal, "_REUTERS_CACHE", {})
    monkeypatch.setattr(naverGlobal, "_throttle", noThrottle)


def testHistoryIsDailyForLongRange(quick, monkeypatch: pytest.MonkeyPatch) -> None:
    """12년 일봉 요청에 월봉 110개를 돌려주어 AAPL, GOOGL, KO 이력이 월봉으로 발행됐다."""
    from dartlab.gather.domains import naverGlobal

    async def resolveCode(*_args, **_kwargs):
        return "AAPL.O"

    monkeypatch.setattr(naverGlobal, "_resolveReutersCode", resolveCode)
    client = _ChartClient({"AAPL.O": ["20261229", "20261230", "20261231"]})
    rows = asyncio.run(naverGlobal.fetchHistory("AAPL", client, start="2015-01-01", end="2026-12-31"))
    assert [row["date"] for row in rows] == ["2026-12-29", "2026-12-30", "2026-12-31"]
    assert client.urls[-1].endswith("/item/AAPL.O/day?startDateTime=20150101&endDateTime=20261231")


def testHistoryFindsClassShareAndRemembersCode(quick) -> None:
    from dartlab.gather.domains import naverGlobal

    client = _ChartClient({"BRKb": ["20261230"], "MSFT.O": ["20261229", "20261230"]})
    assert len(asyncio.run(naverGlobal.fetchHistory("BRK-B", client, start="2026-12-01"))) == 1
    assert len(asyncio.run(naverGlobal.fetchHistory("MSFT", client, start="2026-12-01", limit=1))) == 1
    asked = len(client.urls)
    asyncio.run(naverGlobal.fetchHistory("MSFT", client, start="2026-12-01"))
    assert len(client.urls) == asked + 1


def testHistoryFailureIsNotEmptyHistory(quick) -> None:
    """요청 실패와 잘못된 응답을 자료 없음으로 바꾸지 않는다. 없는 종목만 빈 목록이다."""
    from dartlab.gather.domains import naverGlobal
    from dartlab.gather.types import SourceUnavailableError

    with pytest.raises(SourceUnavailableError) as excInfo:
        asyncio.run(naverGlobal.fetchHistory("AAPL", _ChartClient({}, SourceUnavailableError("network down"))))
    assert isinstance(excInfo.value.__cause__, SourceUnavailableError)
    with pytest.raises(SourceUnavailableError, match="배열"):
        asyncio.run(naverGlobal.fetchHistory("AAPL", type("C", (), {"get": _conflict})()))
    assert asyncio.run(naverGlobal.fetchHistory("NOPE", _ChartClient({}))) == []


async def _conflict(*_args, **_kwargs):
    return _Reply({"code": "StockConflict"})


def test_fetch_price_reuters_failure_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Naver global price의 Reuters 확인 장애를 매핑 없음으로 위장하지 않는다."""
    from dartlab.gather.domains import naverGlobal
    from dartlab.gather.types import SourceUnavailableError

    async def noThrottle():
        return None

    class FailingClient:
        async def get(self, *args, **kwargs):
            raise SourceUnavailableError("network down")

    naverGlobal._REUTERS_CACHE.clear()
    monkeypatch.setattr(naverGlobal, "_SUFFIXES", [""])
    monkeypatch.setattr(naverGlobal, "_throttle", noThrottle)

    with pytest.raises(SourceUnavailableError) as excInfo:
        asyncio.run(naverGlobal.fetchPrice("AAPL", FailingClient()))

    assert isinstance(excInfo.value.__cause__, SourceUnavailableError)
