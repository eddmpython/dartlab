"""analysis 엔진 실제 데이터 스모크 — c.analysis(axis) 핵심 축."""

from __future__ import annotations

import json
from pathlib import Path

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


def _checkOriginal(code, raw, series):
    """독립 검산표로 공개 합본의 공통 누락과 중복, 오계산을 검사한다."""
    from dartlab.ai.tools.engineCall import _summarizeStatement

    fixture = Path(__file__).parents[1] / "fixtures" / "cashFlow.json"
    sources = json.loads(fixture.read_text(encoding="utf-8"))["dartCfsMillions"]
    proof = next(item for item in sources if item["code"] == code and item["year"] == "2026")
    actual = raw.filter(
        (pl.col("bsns_year").cast(pl.String) == proof["year"])
        & pl.col("reprt_code").is_in(["11012", "11014"])
        & (pl.col("sj_div") == "CF")
        & (pl.col("fs_div") == "CFS")
        & pl.col("account_id").str.ends_with("_CashFlowsFromUsedInOperatingActivities")
    ).sort("reprt_code")
    half, nine, quarter = [n * 10**6 for n in proof["operating"]]
    assert actual["rcept_no"].to_list() == proof["receipts"]
    assert actual["currency"].to_list() == ["KRW", "KRW"]
    assert actual["thstrm_amount"].cast(pl.Int64).to_list() == [half, nine]
    key = "operating_cashflow"
    record = series.flowEvidence["2026-Q3"][key]
    assert [op["rceptNo"] for op in record["operands"]] == proof["receipts"][::-1]
    assert record["value"] == quarter == nine - half
    table = pl.DataFrame({"항목": ["영업활동현금흐름"], "snakeId": [key], "2026Q3": [record["value"]]})
    summary = _summarizeStatement("CF", table, selectedPeriod="2026Q3")
    assert summary["currency"] == "KRW" and summary["rows"][0]["value"] == quarter


@pytest.mark.realData
@pytest.mark.integration
@pytest.mark.parametrize("code", ["005930", "000660"])
@pytest.mark.parametrize("source", ["installed", "published"])
def testCashFlowReceipts(code, source, tmp_path):
    """같은 회사의 연속 네 분기를 원문 누적액 두 개까지 역추적한다."""
    from dartlab.core.dataLoader import _dataDir, _download, resolveShardPath
    from dartlab.providers.dart.finance.frameTimeseries import buildTimeseriesFromFrame
    from dartlab.providers.dart.finance.pivot import buildTimeseries

    # CI에 포함된 두 종목의 공통 결산 연도와 공개 자료의 시범 기간을 각각 고정한다.
    # 누락된 분기는 실패로 처리하고 공개 자료는 별도 경로에서 검증한다.
    if source == "published":
        path = tmp_path / f"{code}.parquet"
        _download(code, path, "finance")
        raw = pl.read_parquet(path)
        series, periods = buildTimeseriesFromFrame(raw, stockCode=code)
        _checkOriginal(code, raw, series)
        required = ("2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3")
    else:
        series, periods = buildTimeseries(code)
        raw = pl.read_parquet(resolveShardPath(_dataDir("finance"), code))
        required = ("2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4")
    reportCodes = ("11013", "11012", "11014", "11011")
    for period in required:
        assert period in series.flowEvidence, (code, source, period, periods[-4:])
        for key in ("operating_cashflow", "purchase_of_property_plant_and_equipment"):
            row = series.flowEvidence[period][key]
            operands = row["operands"]
            assert len(operands) == (1 if period.endswith("Q1") else 2)
            amounts = []
            for offset, ref in enumerate(operands):
                assert (ref["stockCode"], ref["fsDiv"], ref["currency"]) == (code, "CFS", "KRW")
                quarter = int(period[-1]) - offset
                assert ref["period"] == f"{period[:4]}-Q{quarter}"
                original = raw.filter(
                    (pl.col("rcept_no") == ref["rceptNo"])
                    & (pl.col("bsns_year").cast(pl.String) == period[:4])
                    & (pl.col("reprt_code") == reportCodes[quarter - 1])
                    & (pl.col("fs_div") == "CFS")
                    & (pl.col("sj_div") == "CF")
                    & (pl.col("account_id") == ref["accountId"])
                    & (pl.col("account_nm") == ref["accountNm"])
                )
                assert original.height == 1 and original["currency"][0] == "KRW"
                amount = int(original["thstrm_amount"][0])
                assert amount == ref["amount"]
                amounts.append(amount)
            assert amounts[0] - sum(amounts[1:]) == row["value"] == series["CF"][key][periods.index(period)]
