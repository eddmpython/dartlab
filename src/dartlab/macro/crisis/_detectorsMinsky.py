"""위기 지표 호환 경로. 계산과 결과 타입은 dartlab.synth.distress.detectorsMinsky에서 정의한다."""

from dartlab.synth.distress.detectorsMinsky import (
    fisherDebtDeflation,
    kooBalanceSheetRecession,
    krHousingFinancialStress,
    minskyPhase,
)

__all__ = ["fisherDebtDeflation", "kooBalanceSheetRecession", "krHousingFinancialStress", "minskyPhase"]
