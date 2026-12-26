"""L1.5 synth/distress — 부도 위험 모델 SSOT.

Campbell-Hilscher-Szilagyi (CHS) 12M PD + Damodaran survival weight.
credit과 analysis가 부도 위험 모델을 공유한다.
credit과 macro는 detectors, creditCycleDetect, excessBondPremium의 순수 계산을 공유한다.

진입점:
    from dartlab.synth.distress import (
        calcCHS, CHSResult,
        extractChsFeatures, computeChsProbability,
        calcSurvivalWeight, applySurvivalWeight,
    )
"""

from __future__ import annotations

from dartlab.synth.distress.chsFeatures import computeChsProbability, extractChsFeatures
from dartlab.synth.distress.chsModel import CHSResult, calcCHS
from dartlab.synth.distress.survival import applySurvivalWeight, calcSurvivalWeight

__all__ = [
    "CHSResult",
    "applySurvivalWeight",
    "calcCHS",
    "calcSurvivalWeight",
    "computeChsProbability",
    "extractChsFeatures",
]
