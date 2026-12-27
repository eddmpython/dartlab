"""재무제표 지표와 예측 결과의 공개 함수 계약을 외부 조회 없이 검증한다."""

from types import SimpleNamespace

import polars as pl
import pytest

from dartlab.analysis.financial import _capitalAllocationPayout as payout
from dartlab.analysis.financial import _forecastCalcsMeta as forecast
from dartlab.analysis.financial import costStructure, intrinsic, scorecard
from dartlab.analysis.forecast import forwardTest
from dartlab.analysis.valuation.types import opinionFromUpside

pytestmark = pytest.mark.unit


def test_common_dividend_and_treasury_totals(monkeypatch):
    from dartlab.providers.dart.panel import text

    rows = [
        {"취득방법(대)": "기타", "기말수량": 123},
        {"취득방법(대)": "총계", "기초수량": 100, "변동수량(취득)": 25, "기말수량": 125},
    ]
    monkeypatch.setattr(text, "panelTableRows", lambda *args, **kwargs: rows)
    frame = pl.DataFrame(
        {
            "항목": ["주당현금배당금 우선주", "주당현금배당금 보통주", "현금배당성향 당기"],
            "2025": ["500", "400", "20"],
        }
    )
    company = SimpleNamespace(stockCode="005930", _cache={}, select=lambda *args: frame)
    dividend = payout.calcDividendDocs(company)
    assert dividend is not None
    assert dividend["dps"] == 400
    assert dividend["payoutRatio"] == 20
    assert dividend["dividendYield"] is None
    treasury = payout.calcTreasuryStockStatus(company)
    assert treasury is not None
    assert treasury["rows"] == [{"method": "총계", "beginShares": 100, "acquired": 25, "endShares": 125}]


def test_forecast_metadata_flags_and_calibration(monkeypatch):
    result = SimpleNamespace(
        method="ensemble",
        confidence="low",
        sources=["consensus"],
        sourceWeights={"consensus": 1},
        warnings=[],
        assumptions=[],
        aiContext={"lifecycle": "mature"},
        forecastable=True,
        scenarios={"bear": [100], "bull": [180]},
    )
    monkeypatch.setattr(forecast, "_runForecastRevenue", lambda company: result)
    series = {"IS": {"sales": [100.0] * 12, "gross_profit": [20.0] * 12}}
    monkeypatch.setattr(forecast, "_getSeriesAndMeta", lambda company: (series, None, None, None, None))
    records = [SimpleNamespace(directionProbability=0.8, directionActual="up") for _ in range(5)]
    records.extend(
        [
            SimpleNamespace(directionProbability=None, directionActual="down"),
            SimpleNamespace(directionProbability=0.9, directionActual=None),
        ]
    )
    monkeypatch.setattr(forwardTest, "loadRecords", lambda code: records)
    company = SimpleNamespace(stockCode="005930", _cache={})
    assert forecast.calcForecastMethodology(company)["lifecycle"] == "mature"
    assert [flag for flag, _ in forecast.calcForecastFlags(company)["flags"]] == ["LOW_CONFIDENCE", "HIGH_UNCERTAINTY"]
    calibration = forecast.calcCalibrationReport(company)
    assert calibration["nRecords"] == 5
    assert calibration["brierScore"] == pytest.approx(0.04)
    ratios = forecast.calcHistoricalRatios(company)
    assert ratios["grossMargin"] == pytest.approx(20)


def test_rnd_statement_value_takes_priority(monkeypatch):
    def select(sheet, keys, *, strict):
        assert sheet == "IS"
        return {"sales": {"2025": 200}} if keys == ["매출액"] else {"research_and_development": {"2025": 10}}

    company = SimpleNamespace(_cache={}, select=select)
    monkeypatch.setattr(costStructure, "toDictBySnakeId", lambda rows: (rows, ["2025"]))
    result = costStructure.calcRndExpense(company)
    assert result["source"] == "IS-line"
    assert result["latest"]["rndIntensity"] == pytest.approx(5)


def test_intrinsic_uses_scorecard_health_and_fcf_growth(monkeypatch):
    ratios = SimpleNamespace(
        netIncomeTTM=100.0, capexTTM=50.0, depreciationTTM=10.0, fcf=40.0, revenueCagr5y=0.1, roic=20
    )
    company = SimpleNamespace(_cache={}, _finance=SimpleNamespace(ratios=ratios))
    monkeypatch.setattr(scorecard, "calcPiotroskiDetail", lambda company: {"total": 9})
    assert intrinsic.calcOwnerEarnings(company)["value"] == pytest.approx(75)
    assert intrinsic.calcMoatProxy(company, wacc=0.09)["spread"] == pytest.approx(11)
    scenarios = intrinsic.calcDcfIntrinsic(company)["scenarios"]
    assert scenarios["bull"]["intrinsic"] > scenarios["base"]["intrinsic"] > scenarios["bear"]["intrinsic"]
    assert intrinsic.calcSnowflake5Score(company)["health"] == pytest.approx(5)


def test_piotroski_timeline_does_not_see_later_years(monkeypatch):
    from dartlab.analysis.financial.research import _scoringDescriptive

    def score(series):
        return SimpleNamespace(total=len(series["IS"]["sales"]), components={})

    monkeypatch.setattr(_scoringDescriptive, "calcPiotroski", score)
    annual = {"IS": {"sales": [100, 110, 130]}}
    company = SimpleNamespace(_cache={}, _buildFinanceSeries=lambda freq: (annual, [2023, 2024, 2025]))
    timeline = scorecard.calcPiotroskiTimeline(company)
    assert [(r["period"], r["score"]) for r in timeline["history"]] == [("2024", 2), ("2025", 3)]


def test_legacy_opinion_distinguishes_absence_from_zero():
    assert opinionFromUpside(None) == "판단 불가"
    assert opinionFromUpside(0) == "보유"
