"""선택 웹 검색 SDK의 입력과 결과 필드를 네트워크 없이 확인한다."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from dartlab.gather.sources.search import _searchTavily, searchAvailable

pytestmark = pytest.mark.unit


def testTavilyClientContract(monkeypatch):
    class SearchClient:
        def __init__(self, *, api_key):
            assert api_key == "offline"

        def search(self, *, query, max_results, search_depth, include_answer, topic, days):
            assert (query, max_results, search_depth, include_answer, topic, days) == (
                "공시",
                3,
                "basic",
                False,
                "news",
                5,
            )
            return {"results": [{"title": "공시자료", "content": "본문", "published_date": "2026-01-01"}]}

    monkeypatch.setitem(sys.modules, "tavily", SimpleNamespace(TavilyClient=SearchClient))
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    assert searchAvailable()["tavily"] is False
    monkeypatch.setenv("TAVILY_API_KEY", "offline")
    assert searchAvailable()["tavily"] is True
    result = _searchTavily("공시", maxResults=3, topic="news", days=5)
    assert [(item.title, item.snippet, item.published) for item in result] == [("공시자료", "본문", "2026-01-01")]
