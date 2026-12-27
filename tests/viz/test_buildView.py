"""시각화 카탈로그에서 분석 모듈 경계와 기간별 근거의 일치를 검증한다."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import polars as pl
import pytest

from dartlab.viz import builder

pytestmark = pytest.mark.unit


def test_build_view_aligns_accounts_analysis_and_evidence_by_period(monkeypatch):
    company = SimpleNamespace(corpName="검증기업")
    monkeypatch.setattr(builder._cache, "getCompany", Mock(return_value=company))
    norm = pl.DataFrame(
        {
            "period": ["2025-FY", "2023-FY", "2024-FY", "2026-Q1"],
            "periodKind": ["annual", "annual", "annual", "quarterly"],
            "sjDiv": ["IS"] * 4,
            "fsDiv": ["CFS"] * 4,
            "accountId": ["ifrs-full_Revenue"] * 4,
            "accountNm": ["매출액"] * 4,
            "ord": [1] * 4,
            "amount": [150, 50, 100, 40],
        }
    )
    raw = Mock(return_value=norm)
    monkeypatch.setattr(builder, "getNormFinance", raw)
    monkeypatch.setattr(builder, "getTtmNorm", Mock(side_effect=AssertionError("원자료 카드")))
    score = Mock(return_value={"history": [{"yr": 2025, "value": 7}, {"yr": 2023, "value": 8}]})
    monkeypatch.setitem(sys.modules, "dartlab.analysis.financial.probe", SimpleNamespace(score=score))
    entry = {
        "title": "매출 및 점수",
        "kind": "trend",
        "topic": "IS",
        "ttmOptOut": True,
        "seriesPlan": [
            {"key": "revenue", "account": "revenue"},
            {"key": "growth", "yoy": "revenue"},
            {"key": "score", "analysisCall": {"module": "financial.probe", "fn": "score", "outputKey": "history"}},
        ],
    }
    monkeypatch.setitem(builder.CATALOG, "probe", entry)
    view = builder.buildView("probe", "005930", nPeriods=2, useTtm=True)
    raw.assert_called_once_with(company)
    score.assert_called_once_with(company)
    assert view["categories"] == view["meta"]["periods"] == view["evidenceBinding"]["periods"] == ["2024-FY", "2025-FY"]
    assert view["evidenceBinding"]["tableRef"] == "finance:005930:IS:annual"
    assert view["meta"]["corpName"] == company.corpName
    assert {s["key"]: s["data"] for s in view["series"]} == {
        "revenue": [100, 150],
        "growth": [None, 50.0],
        "score": [None, 7.0],
    }


@pytest.mark.parametrize(
    ("topic", "plan"),
    [
        ("IS", {"analysisCall": {"module": ".probe", "fn": "score"}}),
        ("analysis..probe", {}),
    ],
)
def test_invalid_analysis_module_is_rejected_before_import(monkeypatch, topic, plan):
    monkeypatch.setattr(builder._cache, "getCompany", Mock(return_value=SimpleNamespace()))
    monkeypatch.setattr(builder, "getNormFinance", Mock(return_value=pl.DataFrame()))
    load = Mock(side_effect=AssertionError("미검증 모듈을 불러올 수 없습니다"))
    monkeypatch.setattr(builder, "importlib", SimpleNamespace(import_module=load))
    entry = {
        "title": "잘못된 모듈",
        "kind": "trend",
        "topic": topic,
        "seriesPlan": [{"key": "score", **plan}],
        "statementsCall": "score",
    }
    monkeypatch.setitem(builder.CATALOG, "invalid", entry)
    with pytest.raises(ValueError, match="모듈 이름"):
        builder.buildView("invalid", "005930")
    load.assert_not_called()
