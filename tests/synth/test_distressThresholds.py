"""신용·주택 스트레스 계산의 단위와 임계점 검증."""

import pytest

from dartlab.synth.distress.creditCycleDetect import classifyCreditCycle
from dartlab.synth.distress.detectorsMinsky import krHousingFinancialStress
from dartlab.synth.distress.excessBondPremium import approximateEBP, classifyEBP

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("spread", "previous", "level", "direction", "phase"),
    [
        (349, 400, "very_tight", "tightening", "expansion"),
        (350, 299, "tight", "widening", "peak"),
        (450, 400, "normal", "stable", "expansion"),
        (600, 500, "wide", "widening", "contraction"),
        (800, 850, "very_wide", "stable", "contraction"),
    ],
)
def testCreditCycleSpreadBoundaries(spread, previous, level, direction, phase):
    result = classifyCreditCycle(spread, previous, loanTightening=0)
    assert (result["hyLevel"], result["hyDirection"], result["phase"]) == (level, direction, phase)
    assert result["loanStandards"] == "neutral" and result["chargeOffTrend"] == "unknown"


@pytest.mark.parametrize(
    ("price", "debt", "stress"),
    [(-5, None, "low"), (-5.1, 5, "moderate"), (-5.1, 5.1, "high"), (10, 8.1, "moderate"), (10.1, 8.1, "high")],
)
def testHousingStressCombinesOverheatingOrCorrectionWithDebt(price, debt, stress):
    result = krHousingFinancialStress(price, debt)
    assert result.stress == stress
    assert result.housePriceYoy == price and result.householdDebtYoy == debt


@pytest.mark.parametrize(
    ("spread", "previous", "premium", "zone", "direction", "recession"),
    [
        (290, None, -0.1, "benign", "stable", False),
        (300, 0.25, 0.0, "caution", "improving", False),
        (350, 0.3, 0.5, "stress", "stable", False),
        (400, 1.2, 1.0, "crisis", "stable", False),
        (401, 0.8, 1.01, "crisis", "worsening", True),
    ],
)
def testPremiumUnitsAndStrictRecessionThreshold(spread, previous, premium, zone, direction, recession):
    """스프레드 bp를 %p로 환산한다. 1.0은 위기 구간이지만 침체 신호는 초과부터다."""
    value = approximateEBP(hySpread=spread, defaultSpreadProxy=300)
    assert value == premium
    result = classifyEBP(value, previous)
    assert (result["zone"], result["direction"]) == (zone, direction)
    assert result["recessionSignal"] is recession
    assert result["ebpChange3m"] == (None if previous is None else round(premium - previous, 3))
