"""판독 원장, 주별 점수, 꼬리 손실 계산의 입력 및 출력 계약."""

import numpy as np
import polars as pl
import pytest

from dartlab.simulate import table, tableUs
from dartlab.simulate.conformal import splitConformalQ
from dartlab.simulate.readingCycle import marketTable
from dartlab.simulate.readingLedger import (
    appendReadingScores,
    appendReadingsFrame,
    readReadings,
    readReadingScores,
)
from dartlab.simulate.readingScorecard import surfaceWeeklySpreads
from dartlab.simulate.residual import residualizeWeekly
from dartlab.simulate.runweek import adaHedgeWeights
from dartlab.simulate.worldScoring import _CvarSpill

pytestmark = pytest.mark.unit


def testConformalThresholdUsesFiniteSampleCorrection():
    assert splitConformalQ(np.array([1, 2, np.nan, 3, 4, 5]), 0.5) == 4
    assert splitConformalQ(np.array([1, 2, 3, 4]), 0.1) == 4
    assert splitConformalQ(np.array([np.nan]), 0.5) == float("inf")


def testMarketRoutesUseRespectiveStatementTables():
    assert marketTable("KR") is table
    assert marketTable("US") is tableUs


def testReadingKeysStaySealedAndScoringIsSeparate(tmp_path):
    frame = pl.DataFrame(
        {
            "week": [202501],
            "code": ["005930"],
            "surface": ["value"],
            "market": ["KR"],
            "asOf": ["20250103"],
            "horizon": [1],
            "direction": [1],
            "score": [0.8],
            "abstainReason": [""],
        }
    )
    appendReadingsFrame(frame, issuedAt="20250103", issuedLive=True, baseDir=tmp_path)
    with pytest.raises(ValueError, match="append-only"):
        appendReadingsFrame(frame, issuedAt="20250104", issuedLive=True, baseDir=tmp_path)
    issued = readReadings(baseDir=tmp_path, live=True, market="KR")
    assert issued is not None
    assert issued.select("stockCode", "issuedAt", "condition").rows() == [("005930", "20250103", None)]

    assert readReadingScores(baseDir=tmp_path) is None
    row = {
        "week": 202501,
        "stockCode": "005930",
        "surface": "value",
        "scoredAt": "20250110",
        "exRaw": 0.1,
        "exNeutral": 0.09,
        "costFloor": 0.01,
        "netExNeutral": 0.08,
        "error": None,
    }
    appendReadingScores([row], baseDir=tmp_path)
    scored = readReadingScores(baseDir=tmp_path)
    assert scored is not None
    assert scored.to_dicts() == [row]


def testWeeklySpreadAndResidualsKeepWeeksIndependent():
    labels = pl.DataFrame(
        {
            "week": [202501] * 4 + [202502] * 4,
            "code": ["A", "B", "C", "D"] * 2,
            "exNeutral": [0.01, 0.03, 0.04, 0.06, 0.02, 0.04, 0.03, 0.05],
        }
    )
    readings = pl.concat(
        [
            labels.select("week", "code", surface=pl.lit(surface), score=pl.Series(scores))
            for surface, scores in (
                ("trend", [0.0, 0.0, 1.0, 1.0] * 2),
                ("reverse", [1.0, 1.0, 0.0, 0.0, 0.8, 0.8, 0.3, 0.3]),
            )
        ]
    )
    spreads = surfaceWeeklySpreads(readings, labels)
    assert spreads.filter(pl.col("surface") == "trend").sort("week")["spread"].to_list() == pytest.approx([0.03, 0.01])
    weights = adaHedgeWeights(spreads)
    assert sum(weights.values()) == pytest.approx(1.0)
    assert weights["trend"] > weights["reverse"]
    residuals = residualizeWeekly(readings, "trend", ["reverse"])
    assert residuals.height == labels.height
    np.testing.assert_allclose(residuals["resid"].to_numpy(), 0.0, atol=1e-12)


def testWeightedCvarSplitsBoundaryWeightWithinEachStrategy():
    spill = _CvarSpill()
    try:
        for ordinal, (value, weight) in enumerate([(-4.0, 3.0), (1.0, 6.0), (-10.0, 1.0)]):
            spill.add(0, 0, ordinal, value, weight)
        spill.add(1, 0, 0, -100.0, 1.0)
        spill.add(0, 1, 0, -200.0, 1.0)
        assert spill.weightedCvar(0, 0, 0.2) == pytest.approx(-7.0)
        assert spill.weightedCvar(1, 0, 0.2) == pytest.approx(-100.0)
    finally:
        spill.close()
