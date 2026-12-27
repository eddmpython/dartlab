"""보고서의 차트 초기화와 동종사 비교 지표의 독립성을 확인한다."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from dartlab.story import charts
from dartlab.story.blocks import ChartBlock, MetricBlock, TextBlock
from dartlab.story.builders.peer import peerPositionBlock

pytestmark = pytest.mark.unit


def test_peer_position_initializes_the_radar_once_and_preserves_zero_values(monkeypatch):
    radar = Mock(return_value={"kind": "radar", "axes": ["quality", "growth"]})
    provider = charts.StoryCharts(
        leverageTrend=Mock(),
        peerRadar=radar,
        marginTrend=Mock(),
        growthYoyBar=Mock(),
        revenueScenarioBand=Mock(),
        sensitivityHeatmap=Mock(),
        saveSvg=Mock(),
        renderAscii=Mock(),
    )
    monkeypatch.setattr(charts, "_charts", None)
    bootstrap = Mock(side_effect=lambda _: charts.registerStoryCharts(provider))
    monkeypatch.setattr(charts, "bootstrap", bootstrap)
    assert peerPositionBlock(None) == []
    bootstrap.assert_not_called()
    data = {
        "quality_pct": 80,
        "growth_pct": 0,
        "op_margin": 0,
        "total_stocks": 50,
        "crossViews": [{"view": "성장", "basis": "낮음"}],
        "narrative": "부채 데이터 부족.",
    }
    blocks = peerPositionBlock(data)
    assert charts.getStoryCharts() is provider
    bootstrap.assert_called_once_with(charts.__name__)
    radar.assert_called_once_with(data)
    assert [b.spec for b in blocks if isinstance(b, ChartBlock)] == [radar.return_value]
    metrics = dict(next(b.metrics for b in blocks if isinstance(b, MetricBlock)))
    assert metrics["이익품질 백분위"] == "상위 20% (80%ile, 50개사 중)"
    assert metrics["성장성 백분위"].startswith("상위 100%")
    assert metrics["영업이익률"] == "0.0%"
    assert [b.text for b in blocks if isinstance(b, TextBlock)] == ["**성장**: 낮음"]

    radar.side_effect = ValueError("축 데이터 부족")
    fallback = peerPositionBlock(data)
    assert fallback == [b for b in blocks if not isinstance(b, ChartBlock)]


def test_missing_chart_registration_is_reported(monkeypatch):
    monkeypatch.setattr(charts, "_charts", None)
    monkeypatch.setattr(charts, "bootstrap", Mock())
    with pytest.raises(RuntimeError, match="보고서 차트"):
        charts.getStoryCharts()
