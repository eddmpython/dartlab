"""데이터 제공자와 서버 사이의 호출 형식 및 공시 식별자 보존을 검증한다."""

from __future__ import annotations

import asyncio
from datetime import date
from types import SimpleNamespace

import polars as pl
import pytest

from dartlab.server.api import dart, macro, priceEvents

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("dateKey", "filed", "titleKey", "numberKey", "market"),
    [
        ("rceptDate", "20260331", "reportNm", "rceptNo", "KR"),
        ("filedAt", "2026-03-31", "formType", "accessionNo", "US"),
    ],
)
def testDisclosuresKeepCompanyFilingSchema(dateKey, filed, titleKey, numberKey, market, monkeypatch):
    table = pl.DataFrame(
        {
            dateKey: [filed, "2025-12-31", None],
            titleKey: ["annual", "old", "unknown"],
            numberKey: ["2026-1", "2025-1", None],
        }
    )
    company = SimpleNamespace(filings=lambda: table)
    monkeypatch.setattr("dartlab.company.Company", lambda code: company)
    result = dart.dartFilings("sample", 1)
    assert result["count"] == 1 and result["total"] == 3
    assert result["rows"][0][numberKey] == "2026-1"
    rows = priceEvents._fetchEvents("sample", None, date(2026, 1, 1), date(2026, 3, 31), market, "disclosure", None)
    assert list(rows) == ["2026-03-31"]
    record = rows["2026-03-31"]["disclosures"][0]
    assert record["title"] == "annual"
    assert record["rceptNo"] == "2026-1"


def testSeriesFrequencyReachesFred(monkeypatch):
    requested = []

    def series(key, *, start, end, freq):
        requested.append((key, start, end, freq))
        return pl.DataFrame({"date": [date(2026, 1, 1)], "value": [1.0]})

    fred = SimpleNamespace(
        series=series,
        meta=lambda key: SimpleNamespace(id=key, title=key, frequency="M", units="index"),
    )
    monkeypatch.setattr(macro, "_getFred", lambda: fred)
    data = asyncio.run(macro.apiFredSeries("sample", "2026-01-01", "2026-01-31", "m", "raw", 12))
    assert requested == [("sample", "2026-01-01", "2026-01-31", "m")]
    assert data["data"][0]["value"] == 1.0


@pytest.mark.parametrize("market", ["KR", "US"])
def testCompanyViewerUsesMarketSource(market, monkeypatch):
    from dartlab.server.api import company
    from dartlab.server.services.companyApi import viewerBlocksFor

    topic = "business"
    source = SimpleNamespace(market=market, stockCode="sample", corpName="예시")
    table = pl.DataFrame({"2025": ["공시 본문"]})
    if market == "KR":
        source.panel = table.with_columns(pl.lit(topic).alias("sectionLeaf"))
    else:
        sections = table.with_columns(
            pl.lit(topic).alias("topic"),
            pl.lit(0).alias("blockOrder"),
            pl.lit("text").alias("blockType"),
        )
        source._docs = SimpleNamespace(sections=sections)
    monkeypatch.setattr(company, "getCompany", lambda code: source)
    blocks = viewerBlocksFor(source, topic)
    assert len(blocks) == 1
    assert blocks[0].data["2025"].to_list() == ["공시 본문"]
    data = company.apiCompanyShowAll("sample", topic)
    assert set(data) == {"stockCode", "corpName", "topic", "blocks", "textDocument"}
    assert data["blocks"][0]["kind"] == "text"
