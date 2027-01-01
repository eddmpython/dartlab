"""빈 종목 목록에는 게시할 산출물이 없다."""

import pytest

from dartlab.pipeline.stages.edgarPrices import runEdgarPrices

pytestmark = pytest.mark.unit


def testEmptyUniverse():
    assert runEdgarPrices(tickers=[], upload=False).report.skip == 1
