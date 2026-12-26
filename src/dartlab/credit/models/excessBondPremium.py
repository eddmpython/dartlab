"""위기 지표 호환 경로. 계산과 결과 타입은 dartlab.synth.distress.excessBondPremium에서 정의한다."""

from dartlab.synth.distress.excessBondPremium import (
    approximateEBP,
    classifyEBP,
)

__all__ = ["approximateEBP", "classifyEBP"]
