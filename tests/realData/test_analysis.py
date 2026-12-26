"""analysis 엔진 실제 데이터 스모크 — c.analysis(axis) 핵심 축."""

from __future__ import annotations

import polars as pl
import pytest


@pytest.mark.realData
@pytest.mark.integration
class TestAnalysisEngine:
    """c.analysis 의 공식 진입점이 실제 데이터로 None 없이 동작."""

    def test_overview_returnsDataFrame(self, samsungRealData):
        """c.analysis() → 전체 분석 DataFrame."""
        result = samsungRealData.analysis()
        assert result is not None
        assert isinstance(result, pl.DataFrame)
        assert result.height > 0

    def test_profitability_returnsDict(self, samsungRealData):
        result = samsungRealData.analysis("profitability")
        assert result is not None
        assert isinstance(result, dict)
        assert result, "profitability 결과가 빈 dict"

    def test_stability_returnsDict(self, samsungRealData):
        result = samsungRealData.analysis("stability")
        assert result is not None
        assert isinstance(result, dict)

    def test_growth_returnsDict(self, samsungRealData):
        result = samsungRealData.analysis("growth")
        assert result is not None
        assert isinstance(result, dict)

    def test_invalidAxis_gracefulFailure(self, samsungRealData):
        """존재하지 않는 axis 는 조용히 실패하지 말고 명시적으로 에러."""
        with pytest.raises((ValueError, KeyError, AttributeError, TypeError)):
            samsungRealData.analysis("definitely_not_an_axis_xyz")


@pytest.mark.realData
@pytest.mark.integration
@pytest.mark.parametrize("code", ["005930", "000660"])
def testCashFlowReceipts(code):
    """같은 회사의 연속 네 분기를 원문 누적액 두 개까지 역추적한다."""
    from dartlab.core.dataLoader import _dataDir, resolveShardPath
    from dartlab.providers.dart.finance.frameTimeseries import buildTimeseriesFromFrame
    from dartlab.providers.dart.finance.pivot import buildTimeseries

    # 정기 검증 대상은 가장 최근 결산을 포함한 고정 기간이다. 새 판본의 누적액도 독립 검산한다.
    assert buildTimeseries(code)
    raw = pl.read_parquet(resolveShardPath(_dataDir("finance"), code))
    series, periods = buildTimeseriesFromFrame(raw, stockCode=code)
    for period in ("2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3"):
        for key in ("operating_cashflow", "purchase_of_property_plant_and_equipment"):
            row = series.flowEvidence[period][key]
            operands = row["operands"]
            assert len(operands) == (1 if period.endswith("Q1") else 2)
            amounts = []
            for ref in operands:
                assert (ref["stockCode"], ref["fsDiv"], ref["currency"]) == (code, "CFS", "KRW")
                source = raw.filter(
                    (pl.col("rcept_no") == ref["rceptNo"])
                    & (pl.col("fs_div") == "CFS")
                    & (pl.col("sj_div") == "CF")
                    & (pl.col("account_id") == ref["accountId"])
                    & (pl.col("account_nm") == ref["accountNm"])
                )
                assert source.height == 1 and source["currency"][0] == "KRW"
                amount = int(source["thstrm_amount"][0])
                assert amount == ref["amount"]
                amounts.append(amount)
            assert amounts[0] - sum(amounts[1:]) == row["value"] == series["CF"][key][periods.index(period)]
