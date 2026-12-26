"""보고서가 차트 생성기와 출력 장치에 요청하는 작업."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from dartlab.core.pluginDiscovery import bootstrap


@dataclass(frozen=True, slots=True)
class StoryCharts:
    """보고서에 들어가는 여섯 종류의 차트와 두 가지 출력 방식."""

    leverageTrend: Callable[[list[dict]], dict | None]
    peerRadar: Callable[[dict], dict | None]
    marginTrend: Callable[[list[dict]], dict | None]
    growthYoyBar: Callable[[list[dict]], dict | None]
    revenueScenarioBand: Callable[[list[dict], dict | None], dict | None]
    sensitivityHeatmap: Callable[[list[dict]], dict | None]
    saveSvg: Callable[[dict, str], bool]
    renderAscii: Callable[[dict, int, int], str]


_charts: StoryCharts | None = None


def registerStoryCharts(charts: StoryCharts) -> None:
    """보고서가 사용할 차트 생성 및 출력 함수를 등록한다."""
    global _charts
    _charts = charts


def getStoryCharts() -> StoryCharts:
    """차트가 필요한 보고서에서만 출력 장치를 초기화한다."""
    if _charts is None:
        bootstrap(__name__)
    if _charts is None:
        raise RuntimeError("보고서 차트 구현이 등록되지 않았습니다.")
    return _charts
