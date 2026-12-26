"""위기 지표 호환 경로. 계산과 결과 타입은 dartlab.synth.distress.detectorsDalio에서 정의한다."""

from dartlab.synth.distress.detectorsDalio import (
    _DALIO_PHASE_LABELS,
    _SUB_PHASE_LABELS,
    _VARIANT_LABELS,
    dalioDebtCyclePhase,
    dalioPolicyLeverStatus,
)

__all__ = [
    "_DALIO_PHASE_LABELS",
    "_SUB_PHASE_LABELS",
    "_VARIANT_LABELS",
    "dalioDebtCyclePhase",
    "dalioPolicyLeverStatus",
]
