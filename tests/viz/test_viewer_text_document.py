import polars as pl
import pytest

from dartlab.providers.dart.viewer import (
    BlockMeta,
    ViewerBlock,
    serializeViewerTextDocument,
    viewerTextDocument,
)

pytestmark = pytest.mark.unit


def _text_block(
    block: int,
    text_type: str,
    texts: dict[str, str],
) -> ViewerBlock:
    ordered = sorted(
        texts.keys(),
        key=lambda period: (int(period[:4]), int(period[5]) if "Q" in period else 5),
    )
    row = {period: texts[period] for period in ordered}
    return ViewerBlock(
        block=block,
        kind="text",
        source="docs",
        data=pl.DataFrame([row]),
        meta=BlockMeta(periods=ordered, rowCount=1, colCount=len(ordered)),
        textType=text_type,
    )


def test_viewer_text_document_groups_heading_and_builds_timeline_views():
    blocks = [
        _text_block(0, "heading", {"2024": "가. 사업 개요", "2025": "가. 회사의 개요"}),
        _text_block(1, "body", {"2024": "사업 개요 본문", "2025": "사업 개요 본문"}),
    ]

    document = viewerTextDocument("businessOverview", blocks)

    assert document is not None
    assert document.latestPeriod is not None
    assert document.latestPeriod.label == "2025"
    assert document.sectionCount == 1

    section = document.sections[0]
    assert section.bodyBlock == 1
    assert section.headingPath[0].text == "가. 회사의 개요"
    assert section.latest is not None
    assert section.latest.period.label == "2025"
    assert section.latest.body == "사업 개요 본문"
    assert section.latest.prevPeriod is not None
    assert section.latest.prevPeriod.label == "2024"
    assert section.timeline[0].period.label == "2025"
    assert section.timeline[0].prevPeriod is not None
    assert section.timeline[0].prevPeriod.label == "2024"
    assert section.status == section.latest.status == section.timeline[0].status == "stable"
    assert document.stableCount == 1 and document.updatedCount == 0


def test_viewer_text_document_marks_stale_latest_sections():
    blocks = [
        _text_block(0, "body", {"2024": "최신 본문"}),
        _text_block(1, "body", {"2021": "과거 본문"}),
    ]

    document = viewerTextDocument("companyOverview", blocks)

    assert document is not None
    assert document.latestPeriod is not None
    assert document.latestPeriod.label == "2024"
    assert document.staleCount == 1
    assert [section.status for section in document.sections] == ["new", "stale"]
    assert document.sections[1].latest is not None
    assert document.sections[1].latest.period.label == "2021"


def test_viewer_text_document_uses_same_freq_for_previous_period():
    blocks = [
        _text_block(
            0,
            "body",
            {
                "2023": "연간 2023",
                "2024Q1": "분기 2024Q1",
                "2025Q1": "분기 2025Q1",
                "2025": "연간 2025",
            },
        ),
    ]

    document = viewerTextDocument("mdna", blocks)

    assert document is not None
    section = document.sections[0]
    previous = {item.period.label: item.prevPeriod.label if item.prevPeriod else None for item in section.timeline}
    assert previous == {"2025": "2023", "2025Q1": "2024Q1", "2024Q1": None, "2023": None}
    assert [item.status for item in section.timeline] == ["updated", "updated", "new", "new"]


def testViewerTextDocumentKeepsLatestParagraphOrderWithoutLegacyDiff():
    blocks = [
        _text_block(
            0,
            "body",
            {
                "2024": "문단 A\n\n문단 B\n\n문단 C",
                "2025": "문단 A\n\n문단 C\n\n문단 D",
            },
        ),
    ]

    document = viewerTextDocument("audit", blocks)

    assert document is not None
    payload = serializeViewerTextDocument(document)
    assert payload is not None
    section = payload["sections"][0]
    assert section["latest"]["body"] == "문단 A\n\n문단 C\n\n문단 D"
    assert section["status"] == section["latest"]["status"] == "updated"
    assert "views" not in section and "diff" not in section["latest"]
    assert [item["period"]["label"] for item in section["timeline"]] == ["2025", "2024"]
    assert [item["status"] for item in section["timeline"]] == ["updated", "new"]


def testViewerCountsCompareBodiesWithinReportTypeAndKeepStaleIndependent():
    blocks = [
        _text_block(0, "body", {"2024": "매출 10", "2025Q1": "매출 20", "2025": "매출 20"}),
        _text_block(1, "body", {"2024": "[요약]&cr;A &amp; B", "2025": "[개요]\nA & B"}),
        _text_block(2, "body", {"2024Q1": "연결 실적", "2025": "연결 실적"}),
        _text_block(3, "body", {"2023": "구형 제품", "2024": "신형 제품"}),
    ]
    payload = serializeViewerTextDocument(viewerTextDocument("businessOverview", blocks))
    assert payload is not None
    assert payload["sectionCount"] == 4
    assert payload["updatedCount"] == payload["stableCount"] == payload["newCount"] == payload["staleCount"] == 1
    updated, stable, new, stale = payload["sections"]
    assert updated["status"] == "updated"
    assert updated["latest"]["prevPeriod"]["label"] == "2024"
    assert stable["status"] == "stable" and stable["latest"]["body"] == "A & B"
    assert new["status"] == new["latest"]["status"] == "new"
    assert new["latest"]["prevPeriod"] is None
    assert stale["status"] == "stale"
    assert stale["latest"]["status"] == stale["timeline"][0]["status"] == "updated"
