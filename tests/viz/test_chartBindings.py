"""화면과 내보내기의 값, 기간, 결측 및 공시 참조 보존."""

import pytest

from dartlab.viz.render.plotly import toPlotly
from dartlab.viz.render.recharts import toRechartsSpec
from dartlab.viz.schema import makeBinding, makeMeta

pytestmark = pytest.mark.unit


def testBothRenderersKeepMissingValuesAndPeriodOrder():
    periods = ["2023", "2024", "2025"]
    binding = makeBinding("005930", "IS", "annual", periods)
    view = {
        "kind": "trend",
        "categories": periods,
        "layout": {"colSpan": 12, "rowSpan": 3},
        "series": [{"key": "revenue", "label": "매출", "data": [1, None, 0]}],
        "meta": makeMeta("005930", periodKind="annual", periods=periods),
        "evidenceBinding": binding,
    }
    spec = toRechartsSpec(view)
    trace = toPlotly(view).data[0]
    assert list(trace.y) == spec["series"][0]["data"] == [1, None, 0]
    assert list(trace.x) == spec["meta"]["periods"] == periods
    assert spec["evidenceBinding"]["tableRef"] == "finance:005930:IS:annual"
    assert spec["layout"]["colSpan"] == 12
