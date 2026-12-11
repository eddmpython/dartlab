"""dFV 적정가 범위와 판단 보류 판정 계약.

적정가 숫자는 dFV 하나다. 신뢰도가 low 이면 한 값 대신 범위와 보류 이유를 싣는다.
은행은 다른 모델로 삼각검증할 수 없어 자기자본비용 ±1%p 폭을 범위로 쓴다.
"""

from __future__ import annotations

import pytest

from dartlab.analysis.valuation._dFVDispatch import _dfvApplyJudgment
from dartlab.analysis.valuation.bankDFV import _bankCoeRange, _bankHoldReason
from dartlab.analysis.valuation.bankValuation import calcBankExcessReturn
from dartlab.analysis.valuation.types import clampHighGrowth, modelLabel


def _dfvOut(confidence: str, checks: list[dict] | None = None) -> dict:
    return {
        "dFV": 100_000,
        "confidence": confidence,
        "primaryModel": "dcf2stage",
        "scenarios": {"bear": 80_000, "base": 100_000, "bull": 130_000},
        "triangulation": {"checks": checks or []},
    }


@pytest.mark.unit
def test_low_confidence_holds_with_range_and_reason():
    out = _dfvOut("low", [{"method": "relative", "value": 300_000, "divergence": 200.0}])
    _dfvApplyJudgment(out)
    assert out["judgment"] == "hold"
    assert out["fairValueRange"] == {"low": 80_000, "high": 300_000, "basis": "triangulation"}
    assert "2단계 DCF" in out["holdReason"]
    assert "상대가치" in out["holdReason"]
    assert "200%" in out["holdReason"]


@pytest.mark.unit
def test_confident_estimate_has_no_hold_reason():
    out = _dfvOut("high")
    _dfvApplyJudgment(out)
    assert out["judgment"] == "estimate"
    assert out["holdReason"] is None
    assert out["fairValueRange"]["basis"] == "scenario"
    assert out["fairValueRange"]["low"] == 80_000
    assert out["fairValueRange"]["high"] == 130_000


@pytest.mark.unit
def test_existing_range_and_reason_are_kept():
    """은행처럼 범위와 이유를 이미 정한 결과는 덮어쓰지 않는다."""
    out = _dfvOut("low")
    out["fairValueRange"] = {"low": 90_000, "high": 110_000, "basis": "costOfEquity±1%p"}
    out["holdReason"] = "이미 정한 이유"
    _dfvApplyJudgment(out)
    assert out["fairValueRange"]["basis"] == "costOfEquity±1%p"
    assert out["holdReason"] == "이미 정한 이유"
    assert out["judgment"] == "hold"


@pytest.mark.unit
def test_blocked_result_is_untouched():
    out = {"dFV": None, "status": "blocked"}
    _dfvApplyJudgment(out)
    assert "judgment" not in out
    assert "fairValueRange" not in out


@pytest.mark.unit
def test_bank_range_brackets_model_value():
    """자기자본비용 ±1%p 범위는 모델 값을 감싼다(자기자본비용이 낮을수록 가치가 크다)."""
    book, roe, ke, g, shares = 60e12, 10.0, 8.3, 2.0, 400_000_000
    rng = _bankCoeRange(calcBankExcessReturn, book, roe, ke, g, shares)
    base = calcBankExcessReturn(bookEquity=book, roe=roe, costOfEquity=ke, growthRate=g, excessReturnYears=10)
    perShare = base["equityValue"] / shares
    assert rng["basis"] == "costOfEquity±1%p"
    assert rng["low"] < perShare < rng["high"]


@pytest.mark.unit
def test_bank_hold_reason_reports_implied_cost_of_equity():
    """PBR 0.5 이면 함의 자기자본비용은 g + (ROE - g) / PBR 이다."""
    book, roe, ke, g, shares = 100e12, 10.0, 8.3, 2.0, 1_000_000_000
    price = 0.5 * book / shares
    reason = _bankHoldReason(price, shares, book, roe, ke, g)
    implied = g + (roe - g) / 0.5
    assert f"{implied:.1f}%" in reason
    assert "높아" in reason


@pytest.mark.unit
def test_bank_hold_reason_needs_price():
    assert _bankHoldReason(None, 1_000, 1e9, 10.0, 8.3, 2.0) is None


@pytest.mark.unit
def test_high_growth_clamp_bounds():
    assert clampHighGrowth(101.8) == 25.0
    assert clampHighGrowth(-30.0) == -5.0
    assert clampHighGrowth(12.0) == 12.0


def _patchSynthesis(monkeypatch, dfv: dict) -> object:
    """calcValuationSynthesis 의 입력(모델 값, dFV, 주가)을 고정한다."""
    import types

    import dartlab.analysis.financial._valuationDeepFuncs as deep
    import dartlab.analysis.valuation.dFV as dfvModule

    models = {
        "companyType": "general",
        "modelWeights": {"DCF": 0.5, "상대가치": 0.5},
        "currency": "KRW",
        "currentPrice": 120_000.0,
        "estimates": [{"method": "DCF", "value": 50_000.0, "weight": 0.5}],
    }
    monkeypatch.setattr(deep, "_historicalValuationBlock", lambda *_a, **_k: None)
    monkeypatch.setattr(deep, "_calcModelValues", lambda _c: models)
    monkeypatch.setattr(deep, "_fetchPriceContext", lambda _c: {"currentPrice": 120_000.0})
    monkeypatch.setattr(deep, "calcReverseImplied", lambda *_a, **_k: None)
    monkeypatch.setattr(dfvModule, "calcDFV", lambda _c, **_k: dfv)
    return types.SimpleNamespace(stockCode="000000", corpName="시험")


@pytest.mark.unit
def test_synthesis_uses_dfv_only(monkeypatch):
    """종합 판정의 적정가와 범위는 dFV 에서 오고, 모델별 값은 dFV 가 비교한 모델만 싣는다."""
    from dartlab.analysis.financial._valuationDeepFuncs import calcValuationSynthesis

    dfv = _dfvOut("high", [{"method": "relative", "value": 110_000, "divergence": 10.0}])
    dfv["currentPrice"] = 120_000
    _dfvApplyJudgment(dfv)
    company = _patchSynthesis(monkeypatch, dfv)
    out = calcValuationSynthesis(company)
    assert out["weightedFairValue"] == 100_000
    assert out["fairValueRange"] == (80_000.0, 130_000.0)
    assert out["verdict"] == "적정"
    assert [(e["method"], e["role"]) for e in out["estimates"]] == [("2단계 DCF", "dFV"), ("상대가치", "삼각검증")]


@pytest.mark.unit
def test_synthesis_holds_when_dfv_holds(monkeypatch):
    from dartlab.analysis.financial._valuationDeepFuncs import calcValuationSynthesis

    dfv = _dfvOut("low", [{"method": "relative", "value": 300_000, "divergence": 200.0}])
    dfv["currentPrice"] = 120_000
    _dfvApplyJudgment(dfv)
    company = _patchSynthesis(monkeypatch, dfv)
    out = calcValuationSynthesis(company)
    assert out["verdict"] == "판단 보류"
    assert out["holdReason"] == dfv["holdReason"]
    assert out["fairValueRange"] == (80_000.0, 300_000.0)


@pytest.mark.unit
def test_model_label_falls_back():
    assert modelLabel("dcf2stage") == "2단계 DCF"
    assert modelLabel(None) == "대표 모델"
