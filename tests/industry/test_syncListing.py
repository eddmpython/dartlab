"""상장법인 목록으로 산업 노드의 회사 목록을 갱신하는 ``syncListing`` 계약."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.unit]


def test_listing_decides_companies_and_names_without_classifying():
    """상장폐지된 회사는 제외하고, 새로 상장한 회사는 사람이 등록할 때까지 분류하지 않은 상태로 추가한다."""
    from dartlab.industry.build.pipeline import syncListing
    from dartlab.industry.types import IndustryNode

    nodes = [
        IndustryNode(stockCode="012510", corpName="더존비즈온", industry="software", stage="solution"),
        IndustryNode(stockCode="030520", corpName="한글과컴퓨터", industry="software", stage="solution", source="docs"),
    ]
    listing = [
        {"종목코드": "030520", "회사명": "한컴", "업종": "소프트웨어 개발 및 공급업", "주요제품": "오피스"},
        {"종목코드": "0155E0", "회사명": "해치텍", "업종": "반도체 제조업", "주요제품": "지자기센서"},
    ]
    kept, added = syncListing(nodes, listing)

    assert (kept.corpName, kept.industry, kept.stage, kept.source) == ("한컴", "software", "solution", "docs")
    assert (added.stockCode, added.industry, added.stage, added.source, added.confidence) == (
        "0155E0",
        "misc",
        "",
        "listing",
        0.0,
    )


def test_registered_override_classifies_the_new_company(monkeypatch):
    from dartlab.industry.build import stage4_review
    from dartlab.industry.build.pipeline import syncListing

    override = {"semiconductor": [{"stockCode": "0155E0", "corpName": "해치텍", "stage": "fabless"}]}
    monkeypatch.setattr(stage4_review, "_loadOverrides", lambda: override)
    (node,) = syncListing([], [{"종목코드": "0155E0", "회사명": "해치텍"}])

    assert (node.industry, node.stage, node.source) == ("semiconductor", "fabless", "manual")
