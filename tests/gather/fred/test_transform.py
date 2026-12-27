"""FRED 시계열의 실제 날짜 간격으로 전년 동기 기준 관측치를 찾는다."""

from __future__ import annotations

from datetime import date, timedelta

import polars as pl
import pytest

from dartlab.gather.fred.transform import _inferPeriod, yoy

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(("days", "period"), [(1, 252), (7, 52), (30, 12), (90, 4), (365, 1)])
def test_yoy_uses_calendar_days(days: int, period: int) -> None:
    start = date(2020, 1, 1)
    dates = [start + timedelta(days=i * days) for i in range(max(3, period + 1))]
    frame = pl.DataFrame({"date": dates, "value": range(1, len(dates) + 1)})
    assert _inferPeriod(frame) == period
    result = yoy(frame)["value_yoy"]
    assert result[:period].null_count() == period
    assert result[period] == pytest.approx(period * 100.0)


def test_missing_dates_keep_monthly_fallback() -> None:
    frame = pl.DataFrame({"date": [None, None, None]}, schema={"date": pl.Date})
    assert _inferPeriod(frame) == 12
