"""적자에 걸친 해의 비율 표기 계약.

흑자 100억이 적자 114억이 되면 증감률은 -214% 로 계산된다. 그 크기는 직전 흑자가 작을수록
커질 뿐이라 읽는 사람에게 남는 것이 없다. 분석 보고서는 그 칸을 적자전환, 흑자전환,
적자지속으로 적는다. 증감률 값 자체는 그대로 두고(다른 판정이 그 값을 읽는다) 표시만 바꾼다.
"""

from __future__ import annotations

import pytest

from dartlab.analysis.financial._seriesMath import _yoy, profitTurn
from dartlab.story.builders.profitability import growthTrendBlock
from dartlab.viz.generators.core import specGrowthYoyBar

pytestmark = pytest.mark.unit


def _row(period: str, cur: float, prev: float, rev: float = 10.0) -> dict:
    return {
        "period": period,
        "revenueYoy": rev,
        "operatingIncomeYoy": _yoy(cur, prev),
        "operatingIncomeTurn": profitTurn(cur, prev),
        "netIncomeYoy": _yoy(cur, prev),
        "netIncomeTurn": profitTurn(cur, prev),
        "totalAssetsYoy": 3.0,
    }


def testTurnLabels() -> None:
    assert profitTurn(-114.0, 100.0) == "적자전환"
    assert profitTurn(50.0, -30.0) == "흑자전환"
    assert profitTurn(-20.0, -30.0) == "적자지속"
    assert profitTurn(120.0, 100.0) is None
    assert profitTurn(None, 100.0) is None


def testYoyValueIsUnchanged() -> None:
    """다른 판정(생애주기, 성장 품질)이 읽는 값이라 계산은 그대로다."""

    assert _yoy(-114.0, 100.0) == -214.0


def testGrowthTableShowsWordsNotMeaninglessPercent() -> None:
    data = {"history": [_row("2025", -114.0, 100.0), _row("2024", 100.0, 80.0)]}

    blocks = growthTrendBlock(data)
    table = next(b for b in blocks if getattr(b, "label", "") == "성장률 추이")
    df = table.df

    assert df["2025"].to_list()[1:3] == ["적자전환", "적자전환"]
    assert df["2024"].to_list()[1] == "+25.0%"
    assert "-214.0%" not in df["2025"].to_list()


def testDistressBlockUsesTheSameBasisAsTheHeaderGrade() -> None:
    """머리 안정성 등급은 최근 4분기 Z'' 를 사용한다. 4막이 연간 값만 적으면 머리는 위험,
    본문은 회색으로 서로 다른 말을 했다(CJ제일제당 2026년 3분기: 1.00 과 2025년 1.10)."""

    from dartlab.story.builders.capital import distressScoreBlock

    data = {
        "status": "ok",
        "latestScore": 1.1,
        "zone": "회색",
        "diagnosticMeta": {"selectedPeriod": "2025"},
        "history": [{"period": "2025", "zScore": 1.1}],
    }
    blocks = distressScoreBlock(data, latestTtm=(1.0, "최근 4분기(2025년 4분기~2026년 3분기)"))
    texts = [b.text for b in blocks if hasattr(b, "text") and isinstance(getattr(b, "text"), str)]
    metrics = next(b for b in blocks if type(b).__name__ == "MetricBlock")

    assert any("1.00, 위험 구간" in t and "2025년은 1.10(회색)" in t for t in texts)
    assert ("판정", "위험") in metrics.metrics


def testGrowthChartReadsTheCalcKeys() -> None:
    """예전에는 calc 가 내지 않는 키(revenueYoY, opYoY)를 읽어 막대가 늘 비어 있었다."""

    spec = specGrowthYoyBar([_row("2025", -114.0, 100.0, rev=7.0), _row("2024", 100.0, 80.0, rev=5.0)])

    assert spec is not None
    revenue, operating = (s["data"] for s in spec["series"])
    assert revenue == [7.0, 5.0]
    assert operating == [None, 25.0]
