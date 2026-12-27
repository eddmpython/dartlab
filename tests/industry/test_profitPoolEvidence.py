"""산업 이익 분포에서 미관측 공정을 제외한다."""

import polars as pl
import pytest

from dartlab.industry.build import financials, pipeline
from dartlab.industry.calcs.profitPoolDynamics import calcProfitPoolDynamics

pytestmark = pytest.mark.unit


def test_leaderAt_excludes_missing_stages(monkeypatch):
    rows = pl.DataFrame(
        {
            "stage": ["a", "b", "a", "b"],
            "연도": ["2024", "2024", "2025", "2025"],
            "영업이익(조)": [2.0, None, None, 1.0],
        }
    )
    monkeypatch.setattr(pipeline, "loadNodes", lambda: [])
    monkeypatch.setattr(financials, "buildTimelineSummary", lambda *args, **kwargs: rows)
    result = calcProfitPoolDynamics("sample")
    assert result["리더_첫해"] == ("a", "a")
    assert result["리더_끝해"] == ("b", "b")
    assert result["판정"] == "이동형"
