"""공시 수집부터 문서 검색까지 형식과 출처를 유지하는지 확인한다."""

from __future__ import annotations

import json

import polars as pl
import pytest

pytestmark = pytest.mark.unit


def testAccountsPreserveReportedYearOrderAndSigns():
    from dartlab.providers._common.tableParser import extractAccounts, extractRawTables

    content = (
        "(단위: 백만원)\n| 항목 | 2025년 | 2024년 |\n|---|---|---|\n| 매출액 | 1,200 | 950 |\n| 영업이익 | 0 | (12) |"
    )
    table = extractRawTables(content)[0]
    assert table["headers"] == ["항목", "2025년", "2024년"]
    assert table["rows"][0] == ["매출액", "1,200", "950"]
    amounts, order = extractAccounts(content)
    assert order == ["매출액", "영업이익"]
    assert amounts == {"매출액": [1200, 950], "영업이익": [0, -12]}


@pytest.mark.parametrize("value", ["△1,200.5", "▲1,200.5", "(1,200.5)"])
def testReportedNegativeAmounts(value):
    from dartlab.providers._common.tableParser import parseAmount

    assert parseAmount(value) == -1200.5


def testMissingAmountDistinctFromReportedZero():
    from dartlab.providers._common.tableParser import parseAmount

    assert parseAmount("-") is None
    assert parseAmount("−") is None
    assert parseAmount("0") == 0


def testStatementsKeepConsolidatedAndSeparateScopes():
    from dartlab.providers.dart.finance.statements import extractConsolidatedContent, extractContent, splitStatements

    consolidated = "연결재무상태표\n자산 100\n연결손익계산서\n매출 150"
    report = pl.DataFrame(
        {
            "section_title": ["재무제표", "연결재무제표 주석", "연결재무제표"],
            "section_content": ["별도 본문", "주석", consolidated],
        }
    )
    assert extractConsolidatedContent(report) == consolidated
    assert extractContent(report, scope="separate") == ("별도 본문", "separate")
    assert splitStatements(consolidated) == {"BS": "연결재무상태표\n자산 100", "PNL": "연결손익계산서\n매출 150"}


def testPanelSectionsKeepTitleOrderAndOnlyStripPeriodTags():
    from dartlab.providers.dart.panel.build.titleRows import parseSectionsByTitle, splitLargeContent
    from dartlab.providers.dart.sectionXml import stripTagsFromSectionsDf

    xml = "<DOC><BODY><TITLE ATOCID='a'>영업</TITLE><P>매출</P><TITLE>재무</TITLE><P>자산</P></BODY></DOC>"
    sections = parseSectionsByTitle(xml)
    assert [(row["title"], row["order"]) for row in sections] == [("영업", 0), ("재무", 1)]
    raw = pl.DataFrame({"topic": ["<P>영업</P>"], "2025Q4": [sections[0]["content"]]})
    assert stripTagsFromSectionsDf(raw).row(0) == ("<P>영업</P>", "매출")
    assert splitLargeContent("첫째\n\n둘째", maxBytes=4) == ["첫째", "둘째"]


def testTableGroupsAlignByLabelAcrossPeriods():
    from dartlab.providers.dart.tableParser import buildTableDataFrame, splitSubtables, tableHeaderHash

    current = "| 계정명 | 금액 |\n|---|---|\n|매출액|20|\n|영업이익|3|"
    prior = "| 계정명 | 금액 |\n|---|---|\n|영업이익|1|\n|매출액|10|"
    assert tableHeaderHash(current) == tableHeaderHash(prior) != "empty"
    assert len(splitSubtables(current + "\n\n" + prior)) == 2
    result = buildTableDataFrame(
        pl.DataFrame({"blockOrder": [1], "2025": [current], "2024": [prior]}),
        ["2025", "2024"],
    )
    assert result.select("항목", "2025", "2024").rows() == [("매출액", "20", "10"), ("영업이익", "3", "1")]


def testManifestRequiresLocalArtifacts(tmp_path):
    from dartlab.providers.dart.search.manifest import indexInfoFromManifest, loadSearchManifest, writeSearchManifest

    manifest = {
        "artifactVersion": "fixture",
        "schemaVersion": 3,
        "builtAt": "2025-04-01",
        "sourceDataAsOf": {"panel": "2025-03-31"},
        "nDocsBySource": {"panel": 3, "filing": 2},
        "requiredFiles": ["index.bin"],
    }
    assert loadSearchManifest(tmp_path) is None
    path = writeSearchManifest(tmp_path, manifest)
    assert loadSearchManifest(tmp_path) == manifest
    missing = indexInfoFromManifest(manifest, codeSchemaVersion=3, indexDir=tmp_path)
    assert missing["manifestErrors"] == ["missingFile:index.bin"]
    (tmp_path / "index.bin").write_bytes(b"abc")
    info = indexInfoFromManifest(manifest, codeSchemaVersion=3, indexDir=tmp_path)
    assert info["available"] and info["nDocs"] == 5
    path.write_text("{", encoding="utf-8")
    assert loadSearchManifest(tmp_path) is None


def testSearchResultsKeepQueryProvenanceAcrossContainers(tmp_path):
    from dartlab.providers.dart.search.resultContract import flattenResultRows, writeResultContractReport

    rows = [{"source": "panel"}, {"source": "news", "query": "기사"}]
    expected = [{"source": "panel", "query": "실적"}, {"source": "news", "query": "기사"}]
    assert flattenResultRows({"rows": [{"query": "실적", "results": rows}]}) == expected
    assert flattenResultRows({"실적": rows}) == expected
    assert "query" not in rows[0]
    report = {"rows": expected}
    target = tmp_path / "search" / "report.json"
    writeResultContractReport(target, report)
    assert json.loads(target.read_text(encoding="utf-8")) == report


def testProxyGridSupportsColspanAndMoney():
    from bs4 import BeautifulSoup

    from dartlab.providers.edgar.report.proxyParse import gridsFromHtml, moneyToFloat, tableGrid

    html = "<table><tr><th colspan='2'>Fees</th></tr><tr><td>Audit</td><td>$1,234.50</td></tr></table>"
    grid = tableGrid(BeautifulSoup(html, "lxml").find("table"))
    assert grid[0] == ["Fees", "Fees"]
    assert gridsFromHtml(html) == [grid]
    assert moneyToFloat(grid[1][1]) == 1234.5
    assert moneyToFloat("N/A") is None


def testEdgarSectionsCountOnlyMaterializedArtifacts(tmp_path, monkeypatch):
    from dartlab.core import dataLoader, edgarClient
    from dartlab.providers.edgar.docs.sections import sectionsBuilder, sectionsStorage

    calls = []
    monkeypatch.setattr(dataLoader, "_getDataRoot", lambda: tmp_path)
    monkeypatch.setattr(edgarClient, "fetchEdgarDocs", lambda ticker, path, **args: calls.append((ticker, path)))
    monkeypatch.setattr(sectionsStorage, "hasSectionsArtifact", lambda ticker: False)
    assert sectionsBuilder.buildEdgarSectionsForTicker("ZZZZ") == {
        "periodsWritten": 0,
        "totalRows": 0,
        "filingsProcessed": 0,
    }
    assert calls == [("ZZZZ", tmp_path / "edgar" / "docs" / "ZZZZ.parquet")]
