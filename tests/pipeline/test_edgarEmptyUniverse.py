"""빈 종목과 빈 날짜에는 게시할 산출물이 없다."""

import pytest

from dartlab.pipeline.stages.edgarPrices import runEdgarPrices, runEdgarPricesDaily

pytestmark = pytest.mark.unit


def testEmptyUniverseAndTradingCalendar():
    assert runEdgarPrices(tickers=[], upload=False).report.skip == 1
    daily = runEdgarPricesDaily(dates=[], polygonKey="test", upload=False)
    assert not daily.changedFiles
