"""하위 엔진의 자료 모양과 기간, 결측 계약."""

import sys
from types import SimpleNamespace

import numpy as np
import polars as pl
import pytest

from dartlab.synth import corporateAggregate as aggregate
from dartlab.synth import newsSentiment, newsTopic, rowAccess, scanBridge
from dartlab.synth.distress.chsModel import calcCHS
from dartlab.synth.turningPoint import injectTurningPoints

pytestmark = pytest.mark.unit


def test_price_outage_returns_no_quote_but_preserves_malformed_data(monkeypatch):
    """공급자 접속 실패는 가격 부재로 처리하고 자료 오류가 포함된 실패는 전파한다."""
    from unittest.mock import Mock

    from dartlab.core.sourceErrors import SourceAttemptsExhaustedError, SourceUnavailableError
    from dartlab.gather import entry
    from dartlab.synth.marketDataAccess import fetchOhlcv

    provider = Mock()
    monkeypatch.setattr(entry, "GatherEntry", lambda: provider)
    outage = [("primary", ExceptionGroup("시세", [OSError()])), ("secondary", SourceUnavailableError())]
    provider.side_effect = SourceAttemptsExhaustedError("history", outage)
    assert fetchOhlcv("005930") is None
    provider.assert_called_once_with("price", "005930")
    invalid = SourceAttemptsExhaustedError("history", [*outage, ("other", ValueError("종가 오류"))])
    provider.side_effect = invalid
    with pytest.raises(SourceAttemptsExhaustedError) as caught:
        fetchOhlcv("005930")
    assert caught.value is invalid


def test_sentiment_classification_uses_highest_label_and_preserves_batch_order(monkeypatch):
    calls = []

    def pipeline(task, *, model, top_k):
        calls.append((task, model, top_k))
        return lambda titles: [
            [{"label": "neutral", "score": 0.2}, {"label": "negative", "score": 0.8}],
            {"label": "positive", "score": 0.7},
        ]

    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(pipeline=pipeline))
    result = newsSentiment.scoreNewsBatch(pl.DataFrame({"title": ["A", "B"]}), market="US")
    assert calls == [("text-classification", "ProsusAI/finbert", None)]
    assert result["sentiment_score"].to_list() == [-0.8, 0.7]
    assert result["sentiment_label"].to_list() == ["neg", "pos"]


def test_malformed_batch_rolls_back_partial_scores_and_marks_dictionary_source(monkeypatch):
    def classify(titles):
        if len(titles) == 1:
            return [{"label": "positive", "score": 0.95}]
        return [{"label": "positive", "score": 0.8}, []]

    monkeypatch.setattr(newsSentiment, "_hfPipelineOrNone", lambda market: ("local", classify, "classifier"))
    headlines = pl.DataFrame({"title": ["A", "B", "C"]})
    result = newsSentiment.scoreNewsBatch(headlines, batchSize=2)
    expected = newsSentiment.scoreNewsBatch(headlines.head(2), model="lm_dict")
    assert result.head(2).equals(expected)
    assert result["model_version"].to_list() == ["lm_dict_v1", "lm_dict_v1", "classifier"]
    assert result["sentiment_score"][-1] == 0.95


@pytest.mark.parametrize("confidence", [np.array([0.8] * 10), np.array([[0.2, 0.8]] * 10), None])
def test_topic_labels_and_document_confidence_or_query_fallback(monkeypatch, confidence):
    model = SimpleNamespace(
        fit_transform=lambda titles: ([0, 1, -1] + [0] * 7, confidence),
        get_topic_info=lambda: {"Topic": np.array([0, 1, -1])},
        get_topic=lambda tid: [("금리", 0.4), ("투자", 0.3), ("환율", 0.2), ("추가", 0.1)] if tid == 0 else False,
    )
    monkeypatch.setattr(newsTopic, "_bertopicOrNone", lambda: lambda **kwargs: model)
    monkeypatch.setitem(
        sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=lambda name: object())
    )
    result = newsTopic.clusterNewsTopics(pl.DataFrame({"title": ["기사"] * 10, "query": ["키워드"] * 10}))
    if confidence is None:
        assert result["topic_label"].to_list() == ["키워드"] * 10
    else:
        assert result["topic_label"].head(3).to_list() == ["금리 투자 환율", "topic_1", "outlier"]
        assert result["topic_prob"].to_list() == pytest.approx([0.8] * 10)


def test_account_snapshot_is_shared_across_corporate_signals(monkeypatch):
    annual = pl.DataFrame({"bsns_year": ["2024", "2025"]})
    total = annual.rename({"bsns_year": "year"}).with_columns(
        pl.Series("total", [100.0, 110.0]), pl.lit(2).alias("count"), pl.Series("median_ratio", [100.0, 103.1])
    )
    monkeypatch.setattr(aggregate, "_extract_annual_consolidated", lambda df: df)
    monkeypatch.setattr(aggregate, "_sum_account_bridge", lambda *args: total)
    monkeypatch.setattr(aggregate, "_median_ratio_bridge", lambda *args: total)

    def account(df, name, *, year):
        if name == "이자비용":
            return {"a": 10, "b": 10}
        return {"a": 5 if year == "2025" else 15, "b": 20, "c": 0}

    monkeypatch.setattr(scanBridge, "getAccountValue", account)
    earnings = aggregate.aggregateEarningsCycle(annual)
    assert earnings.currentDirection == "expanding"
    assert earnings.yoyChanges == [None, 10.0]
    distress = aggregate.ponziRatio(annual)
    assert distress.ratios == [0.0, 0.5]
    leverage = aggregate.leverageCycle(annual)
    assert leverage.currentLevel == pytest.approx(103.1)
    assert leverage.trend == "rising"


def test_row_conversions_keep_zero_separate_from_missing():
    row = {"Value": 0, "evidence": "공시"}
    assert rowAccess.rowsOf(row) == rowAccess.rowsOf([row]) == rowAccess.rowsOf(pl.DataFrame([row])) == [row]
    assert rowAccess.firstValue(row, "value", "evidence") == 0
    assert rowAccess.evidenceSummary([row]) == "공시"
    assert rowAccess.toFloat("0") == 0
    assert rowAccess.toFloat("nan") is None
    assert rowAccess.strictFloat(True) is None
    assert rowAccess.strictFloat("0") is None
    assert rowAccess.pctChange(0, 0) is None
    assert rowAccess.pctChange(0, -12) == 1


def test_missing_required_input_is_not_a_zero_probability():
    assert calcCHS(None, 100, 10, 200, 100, 0.2) is None
    assert calcCHS(0, 100, 10, 200, 100, 0.2) is not None


def test_turning_points_do_not_invent_a_missing_period():
    history = [{"period": str(2025 - i), "margin": v} for i, v in enumerate((20, 10, 10, 10))]
    assert injectTurningPoints(history, seriesKey="margin")[0]["period"] == "2025"
    del history[0]["period"]
    assert injectTurningPoints(history, seriesKey="margin") == []
