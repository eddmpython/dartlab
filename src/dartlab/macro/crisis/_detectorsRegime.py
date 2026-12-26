"""위기 지표 호환 경로. 계산과 결과 타입은 dartlab.synth.distress.detectorsRegime에서 정의한다."""

from dartlab.synth.distress.detectorsRegime import (
    _beautifulDeleveragingSubPhase,
    _dalioRegimeVariant,
    _oneSidedHpTrend,
)

__all__ = ["_beautifulDeleveragingSubPhase", "_dalioRegimeVariant", "_oneSidedHpTrend"]
