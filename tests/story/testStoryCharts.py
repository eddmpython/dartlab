"""보고서의 차트 생성, 이미지 연결, 터미널 출력 회귀 시험."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from dartlab.story.blocks import ChartBlock
from dartlab.story.charts import getStoryCharts
from dartlab.story.formats import renderAscii, renderHtml, renderMarkdown

pytestmark = pytest.mark.unit


def _report(spec: dict) -> SimpleNamespace:
    section = SimpleNamespace(key="수익구조", title="수익 구조", blocks=[ChartBlock(spec)], threads=[], summary="")
    return SimpleNamespace(
        corpName="테스트기업",
        stockCode="000000",
        summaryCard=None,
        circulationSummary="",
        sections=[section],
        layout=SimpleNamespace(detail=True),
    )


def testChartGenerators() -> None:
    from dartlab.viz import generators

    charts = getStoryCharts()
    history = [{"period": "2024", "debtRatio": 50.0, "revenue": 100.0, "operatingMargin": 0.2}]
    peer = {"profitability_pct": 90, "debt_pct": 10}
    grid = [{"wacc": 0.1, "g": 0.05, "fairValue": 100}]
    assert charts.marginTrend(history) == generators.specMarginTrend(history)
    assert charts.leverageTrend(history) == generators.specLeverageTrend(history)
    assert charts.growthYoyBar(history) == generators.specGrowthYoyBar(history)
    assert charts.peerRadar(peer) == generators.specPeerRadar(peer)
    assert charts.revenueScenarioBand(history, None) == generators.specRevenueScenarioBand(history, None)
    assert charts.sensitivityHeatmap(grid) == generators.specSensitivityHeatmap(grid)


@pytest.mark.parametrize("saved", [True, False])
def testStorySvgExport(monkeypatch, tmp_path, saved) -> None:
    from dartlab.viz.spec import VizSpec

    paths = []

    def save(spec, path):
        paths.append(path)
        return saved

    monkeypatch.setattr(VizSpec, "toImage", save)
    report = _report({"title": "Sales", "chartType": "line", "series": [{"data": [10, 20]}]})
    html = renderHtml(report, chartDir=str(tmp_path))
    markdown = renderMarkdown(report, chartDir=str(tmp_path))
    assert paths == [f"{tmp_path}/chart-Sales.svg"] * 2
    if saved:
        assert "src='assets/chart-Sales.svg'" in html
        assert "![Sales](assets/chart-Sales.svg)" in markdown
    else:
        assert "data-spec=" in html and "<img " not in html
        assert "*[chart: Sales]*" in markdown


def testStoryAsciiUsesProvidedWidth() -> None:
    from dartlab.viz import renderAscii as chartAscii

    history = [{"period": "2024", "debtRatio": 40.0}, {"period": "2025", "debtRatio": 60.0}]
    spec = getStoryCharts().leverageTrend(history)
    expected = chartAscii(spec, width=60, height=12)
    rendered = renderAscii(_report(spec), width=64)
    assert expected and "\n".join(f"  {line}" for line in expected.split("\n")) in rendered
