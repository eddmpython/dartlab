"""위기 지표 호환 경로. 계산과 결과 타입은 dartlab.synth.distress.detectorTypes에서 정의한다."""

from dartlab.synth.distress.detectorTypes import (
    CreditGapResult,
    DalioPhaseResult,
    DalioPolicyLeverResult,
    FisherDeflationResult,
    GHSResult,
    KooRecessionResult,
    KRHousingStressResult,
    MinskyPhaseResult,
    RecessionDashboard,
)

__all__ = [
    "CreditGapResult",
    "DalioPhaseResult",
    "DalioPolicyLeverResult",
    "FisherDeflationResult",
    "GHSResult",
    "KRHousingStressResult",
    "KooRecessionResult",
    "MinskyPhaseResult",
    "RecessionDashboard",
]
