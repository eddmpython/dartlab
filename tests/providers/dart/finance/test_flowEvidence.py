"""공시 시트 선택부터 분기 차분까지 값과 근거를 함께 검산한다."""

import json
from pathlib import Path

import polars as pl
import pytest

from dartlab.providers.dart.finance import pivot
from dartlab.providers.dart.finance.frameTimeseries import buildTimeseriesFromFrame

pytestmark = pytest.mark.unit

_CF = "operating_cashflow"
_CAPEX = "purchase_of_property_plant_and_equipment"
_ORIGINAL = "20250515000001"
_AMENDED = "20250601000002"
_RECEIPTS = [_ORIGINAL, "20250814000001", "20251114000001", "20260310000001"]


def _row(q: int, amount: int | None, *, capex: bool = False, **fields) -> dict:
    return {
        "bsns_year": "2025",
        "reprt_nm": f"{q}분기",
        "rcept_no": _RECEIPTS[q - 1],
        "fs_div": "CFS",
        "currency": "KRW",
        "sj_div": "CF",
        "account_id": "ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"
        if capex
        else "ifrs-full_CashFlowsFromUsedInOperatingActivities",
        "account_nm": "유형자산의 취득" if capex else "영업활동현금흐름",
        "account_detail": "-",
        "thstrm_amount": str(amount) if amount is not None else None,
        "thstrm_add_amount": None,
        **fields,
    }


def testQuarterAndAnnualFlowsPreserveBothSourceReceipts():
    """같은 원문이 앞 분기 누적액이자 다음 차분의 차감액일 때 참조를 공유한다."""
    frame = pl.DataFrame([_row(q, q * 100) for q in range(1, 5)] + [_row(1, -20, capex=True), _row(2, -20, capex=True)])
    series, periods = buildTimeseriesFromFrame(frame, stockCode="005930")
    assert set(series) == {"BS", "IS", "CF"}
    assert series["CF"][_CF] == [100] * 4
    assert series["CF"][_CAPEX] == [-20, 0, None, None]
    annual, _ = pivot._aggregateAnnual(series, periods)
    assert annual["CF"][_CF] == [400]
    assert annual["CF"][_CAPEX] == [None]
    evidence = annual.flowEvidence
    assert evidence == series.flowEvidence
    q2 = evidence["2025-Q2"]
    assert [op["rceptNo"] for op in q2[_CF]["operands"]] == _RECEIPTS[1::-1]
    assert [op["amount"] for op in q2[_CF]["operands"]] == [200, 100]
    assert q2[_CF]["operands"][1] is evidence["2025-Q1"][_CF]["operands"][0]
    assert q2[_CAPEX]["value"] == 0
    assert q2[_CAPEX]["operands"][0]["accountNm"] == "유형자산의 취득"
    assert q2[_CAPEX]["operands"][0]["stockCode"] == "005930"
    assert q2[_CAPEX]["operands"][0]["currency"] == "KRW"
    assert q2[_CAPEX]["operands"][0]["multiplier"] == 1
    normalized, _ = pivot._normalizeFinanceFrame(frame)
    legacy = pivot._pivotToSeriesLegacy(normalized, periods, stockCode="005930")
    assert legacy.flowEvidence == evidence


@pytest.mark.parametrize("currency", [None, "  ", "absent"])
def testUnverifiedIncomeCurrencyBlocksReportedAndDerivedTotals(currency):
    """접수번호가 있는 공시에서 통화 누락을 원화나 실제 0으로 해석하지 않는다."""
    raw = pl.DataFrame([_sales(q, 10, q * 10, currency=currency) for q in range(1, 5)])
    if currency == "absent":
        raw = raw.drop("currency")
    series, periods = buildTimeseriesFromFrame(raw)
    assert series["IS"].get("sales", [None] * 4) == [None] * 4
    cumulative, _ = pivot._aggregateCumulative(series, periods)
    annual, _ = pivot._aggregateAnnual(series, periods)
    assert not any(value is not None for value in cumulative["IS"].get("sales", []))
    assert not any(value is not None for value in annual["IS"].get("sales", []))


@pytest.mark.parametrize("change", [{"fs_div": "OFS"}, {"currency": "USD"}])
def testIncomparableSecondQuarterPreservesOnlyFirstAndFourth(change):
    """2분기의 연결 범위나 통화가 다르면 2·3분기와 연간 합계만 보류한다."""
    rows = [_row(1, 100), _row(2, 70, **change), _row(3, 300), _row(4, 400)]
    series, periods = buildTimeseriesFromFrame(pl.DataFrame(rows))
    assert series["CF"][_CF] == [100, None, None, 100]
    assert pivot._aggregateAnnual(series, periods)[0]["CF"][_CF] == [None]
    for q in (2, 3):
        record = series.flowEvidence[f"2025-Q{q}"][_CF]
        assert record["reason"] == "missing_comparable_prior"
        assert len(record["operands"]) == 1


@pytest.mark.parametrize("reverse", [False, True])
def testAmendmentIsChosenByAvailabilityAndReplacesEntireSheet(reverse):
    """정정본에 없는 항목은 과거 판본으로 복원하지 않는다."""
    rows = [_row(1, 100), _row(1, 20, capex=True), _row(1, 105, rcept_no=_AMENDED), _row(2, 220)]
    frame = pl.DataFrame(rows[::-1] if reverse else rows)
    assert buildTimeseriesFromFrame(frame, asOf="20250514") is None
    early, _ = buildTimeseriesFromFrame(frame, asOf="2025-05-31")
    assert early["CF"][_CF] == [100]
    assert early["CF"][_CAPEX] == [20]
    assert early.flowEvidence["2025-Q1"][_CF]["operands"][0]["rceptNo"] == _ORIGINAL
    latest, _ = buildTimeseriesFromFrame(frame)
    assert latest["CF"][_CF] == [105, 115]
    assert _CAPEX not in latest["CF"]
    previous = latest.flowEvidence["2025-Q2"][_CF]["operands"][1]
    assert previous["rceptNo"] == _AMENDED
    assert previous["priorRceptNo"] == _ORIGINAL
    assert previous["availableAt"] == "2025-06-01"


@pytest.mark.parametrize("receipts", [("A", "B"), (_ORIGINAL, "20250515000002")])
def testUnknownFilingOrderWithholdsAmountAndReceipt(receipts):
    """가용일 미상 또는 같은 날의 판본은 입수 순서로 정하지 않는다."""
    frame = pl.DataFrame([_row(1, 100, rcept_no=receipts[0]), _row(1, 105, rcept_no=receipts[1])])
    for source in (frame, frame.reverse()):
        series, _ = buildTimeseriesFromFrame(source)
        assert series["CF"][_CF] == [None]
        item = series.flowEvidence["2025-Q1"][_CF]
        assert item["reason"] == "ambiguous_filing"
        assert item["operands"][0]["rceptNo"] is None


def testConflictingAmountsWithoutReceiptAreNotResolvedByRowOrder():
    """접수번호 열이 없는 자료도 서로 다른 두 금액 중 임의로 하나를 표시하지 않는다."""
    raw = pl.DataFrame([_row(1, 100), _row(1, 105), _row(2, 200)]).drop("rcept_no")
    for frame in (raw, raw.reverse()):
        series, _ = buildTimeseriesFromFrame(frame)
        assert series["CF"][_CF] == [None, None]
        assert series.flowEvidence["2025-Q1"][_CF]["reason"] == "ambiguous_filing"
    missing, _ = buildTimeseriesFromFrame(raw.head(1).drop("thstrm_amount"))
    assert missing.flowEvidence["2025-Q1"][_CF]["reason"] == "missing_amount"


def testMixedCompanyFramesWithholdSeries():
    """회사 두 개의 누적액을 같은 계정으로 차감하지 않는다."""
    frame = pl.DataFrame([_row(1, 100, stock_code="005930"), _row(2, 200, stock_code="000660")])
    assert buildTimeseriesFromFrame(frame) is None
    assert buildTimeseriesFromFrame(frame.head(1), stockCode="000660") is None


def testDebtEvidenceRetainsDistinctIdsAndWithholdsDuplicateAmounts():
    """같은 이름의 유동·비유동 차입금을 분리하고 중복 계정의 금액은 보류한다."""
    current = "ifrs-full_CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings"
    longTerm = "ifrs-full_LongtermBorrowings"
    cash = "ifrs-full_CashAndCashEquivalents"
    frame = pl.DataFrame(
        [
            _row(1, 150, sj_div="BS", account_id=current, account_nm="차입금"),
            _row(1, 420, sj_div="BS", account_id=longTerm, account_nm="차입금"),
            _row(1, 70, sj_div="BS", account_id=cash, account_nm="현금및현금성자산"),
            _row(1, 80, sj_div="BS", account_id=cash, account_nm="현금및현금성자산"),
        ]
    )
    series, periods = buildTimeseriesFromFrame(frame, stockCode="000660")
    annual, _ = pivot._aggregateAnnual(series, periods)
    debt = annual.debtEvidence["2025-Q1"]
    assert debt[current]["amount"] == 150 and debt[longTerm]["amount"] == 420
    assert debt[longTerm]["stockCode"] == "000660"
    assert debt[longTerm]["rceptNo"] == _ORIGINAL and debt[longTerm]["currency"] == "KRW"
    assert debt[cash]["amount"] is None and debt[cash]["reason"] == "duplicate_account"


def testCacheKeyIncludesSourceRevisionAndAsOf(monkeypatch, tmp_path):
    """같은 종목을 정정 전후로 조회하고 파일을 갱신해도 금액과 접수번호가 일치한다."""
    from dartlab.core import dataLoader

    path = tmp_path / "005930.parquet"
    rows = [_row(1, 100), _row(1, 105, rcept_no=_AMENDED)]
    pl.DataFrame(rows).write_parquet(path)
    monkeypatch.setattr(dataLoader, "_dataDir", lambda category: tmp_path)
    monkeypatch.setattr(dataLoader, "loadData", lambda *args, **kwargs: pl.read_parquet(path))
    for cutoff, amount, receipt in [
        ("20250601", 105, _AMENDED),
        ("20250515", 100, _ORIGINAL),
        ("20250601", 105, _AMENDED),
    ]:
        series, _ = pivot.buildTimeseries("005930", asOf=cutoff)
        assert series["CF"][_CF] == [amount]
        assert series.flowEvidence["2025-Q1"][_CF]["operands"][0]["rceptNo"] == receipt
    pl.DataFrame(rows[:1]).write_parquet(path)
    updated, _ = pivot.buildTimeseries("005930", asOf="20250601")
    assert updated["CF"][_CF] == [100]
    assert updated.flowEvidence["2025-Q1"][_CF]["operands"][0]["rceptNo"] == _ORIGINAL


def _sales(q: int, quarter: int | None, reported: int | None = None, **fields) -> dict:
    return _row(
        q,
        quarter,
        sj_div="CIS",
        account_id="ifrs-full_Revenue",
        account_nm="매출액",
        thstrm_add_amount=None if reported is None else str(reported),
        **fields,
    )


@pytest.mark.parametrize("reverse", [False, True])
def testConflictingAmountsWithReceiptBlockQuarterAndFollowingDifference(reverse):
    """하나의 접수번호에 여러 누적액이 있으면 분기 피벗과 후속 차분 모두 보류한다."""
    rows = [_row(1, 100), _row(1, 120), _row(2, 300), _row(3, 400)]
    series, periods = buildTimeseriesFromFrame(pl.DataFrame(rows[::-1] if reverse else rows))
    assert series["CF"][_CF] == [None, None, 100]
    assert series.flowEvidence["2025-Q1"][_CF]["reason"] == "ambiguous_filing"
    assert series.flowEvidence["2025-Q2"][_CF]["operands"][1]["amount"] is None
    assert pivot._aggregateCumulative(series, periods)[0]["CF"][_CF] == [None] * 3
    assert pivot._aggregateAnnual(series, periods)[0]["CF"][_CF] == [None]


@pytest.mark.parametrize("reverse", [False, True])
def testSameReceiptCopiesUseOneOperand(reverse):
    """반복 행이나 빈 행은 분기 결과와 다음 차감의 기준을 변경하지 않는다."""
    rows = [_row(1, None), _row(1, 100), _row(1, 100), _row(2, 300)]
    series, _ = buildTimeseriesFromFrame(pl.DataFrame(rows[::-1] if reverse else rows))
    assert series["CF"][_CF] == [100, 200]
    evidence = series.flowEvidence
    assert evidence["2025-Q2"][_CF]["operands"][1] is evidence["2025-Q1"][_CF]["operands"][0]


@pytest.mark.parametrize("change", [{"fs_div": "OFS"}, {"currency": "USD"}])
def testIncomeWithoutReportedTotalRequiresComparableQuarters(change):
    """서로 다른 기준의 독립된 3개월 금액을 하나의 누적액으로 합산하지 않는다."""
    series, periods = buildTimeseriesFromFrame(pl.DataFrame([_sales(1, 100), _sales(2, 300, **change)]))
    assert series["IS"]["sales"] == [100, 300]
    cumulative, _ = pivot._aggregateCumulative(series, periods)
    annual, years = pivot._aggregateAnnual(series, periods)
    assert cumulative["IS"]["sales"] == [100, None]
    assert annual["IS"]["sales"] == [None]
    assert annual.aggregateEvidence["IS", "sales", years[0]].method == "incomparable_basis"


@pytest.mark.parametrize("basis", [("CFS", "OFS"), ("OFS", "CFS")])
@pytest.mark.parametrize("reported", [0, 335])
def testReportedSemiannualAmountAndSourceSurviveScopeChange(basis, reported):
    """상반기 누적액에 이전 분기의 다른 연결 범위가 유입되지 않는다."""
    rows = [_sales(1, 100, 100, fs_div=basis[0]), _sales(2, 300, reported, fs_div=basis[1])]
    raw = pl.DataFrame(rows)
    series, periods = buildTimeseriesFromFrame(raw)
    assert series["IS"]["sales"] == [100, 300]
    normalized, _ = pivot._normalizeFinanceFrame(raw)
    legacy = pivot._pivotToSeriesLegacy(normalized, periods)
    for source in (series, legacy):
        cumulative, _ = pivot._aggregateCumulative(source, periods)
        annual, years = pivot._aggregateAnnual(source, periods)
        assert cumulative["IS"]["sales"] == [100, reported]
        assert annual["IS"]["sales"] == [reported]
        total = annual.aggregateEvidence["IS", "sales", years[0]]
        assert total == cumulative.aggregateEvidence["IS", "sales", "2025-Q2"]
        assert total.value == reported and total.method == "reported"
        (operand,) = total.sources
        assert (operand.fsDiv, operand.currency, operand.rceptNo) == (basis[1], "KRW", _RECEIPTS[1])
        assert (operand.period, operand.quarter, operand.reported) == ("2025-Q2", 300, reported)


def testAnnualFilingIsIndependentOfEarlierQuarterScope():
    """연간 손익은 같은 사업보고서의 누적액으로 확정하고 4분기 단독액과 구분한다."""
    rows = [_sales(1, 100, 100, fs_div="OFS"), _sales(2, 20, 140), _sales(3, 60, 200), _sales(4, 240)]
    series, periods = buildTimeseriesFromFrame(pl.DataFrame(rows))
    assert series["IS"]["sales"] == [100, 20, 60, 40]
    annual, _ = pivot._aggregateAnnual(series, periods)
    cumulative, _ = pivot._aggregateCumulative(series, periods)
    assert annual["IS"]["sales"] == [240]
    assert cumulative["IS"]["sales"] == [100, 140, 200, 240]
    assert annual.aggregateEvidence["IS", "sales", "2025"].sources[0].rceptNo == _RECEIPTS[3]


def testSameScopeQuarterSumRetainsBothReceipts():
    """누적액이 없고 단독분기의 기준이 동일하면 합계와 각 근거를 함께 제공한다."""
    series, periods = buildTimeseriesFromFrame(pl.DataFrame([_sales(1, 100), _sales(2, 0)]))
    cumulative, _ = pivot._aggregateCumulative(series, periods)
    total = cumulative.aggregateEvidence["IS", "sales", "2025-Q2"]
    assert total.value == 100 and total.method == "quarter_sum"
    assert [row.rceptNo for row in total.sources] == _RECEIPTS[:2]


def testMissingFilingCurrencyColumnPreservesReceipts():
    rows = pl.DataFrame([_row(1, 100), _row(2, 170)]).drop("currency")
    series, periods = buildTimeseriesFromFrame(rows)
    assert series["CF"][_CF] == [None, None]
    for period, receipt in zip(periods, _RECEIPTS[:2], strict=True):
        result = series.flowEvidence[period][_CF]
        assert result["reason"] == "missing_currency"
        assert result["operands"][0]["rceptNo"] == receipt


_WEB = json.loads(Path("tests/fixtures/cashFlow.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("proof", _WEB["dartCfsMillions"])
def testDartOriginalAndTool(proof):
    """연결 현금흐름표 당기 누적 열과 분기 결과의 원 단위 값, 접수번호를 대조한다."""
    from urllib.parse import parse_qs, urlparse

    from dartlab.ai.tools.engineCall import _summarizeStatement

    year = proof["year"]
    receipts = proof["receipts"]
    assert [parse_qs(urlparse(url).query)["rcpNo"][0] for url in proof["urls"]] == receipts
    first, second, expected = proof["operating"]
    assert second - first == expected
    if year == "2019":
        source = pl.read_parquet(Path("tests/fixtures/dart/finance") / (proof["code"] + ".parquet"))
        actual = source.filter(
            (pl.col("bsns_year") == year)
            & pl.col("reprt_code").is_in(["11012", "11014"])
            & (pl.col("fs_div") == "CFS")
            & (pl.col("sj_div") == "CF")
            & pl.col("account_id").str.ends_with("_CashFlowsFromUsedInOperatingActivities")
        ).sort("reprt_code")
        assert actual["rcept_no"].to_list() == receipts
        assert actual["currency"].to_list() == ["KRW", "KRW"]
        assert actual["thstrm_amount"].cast(pl.Int64).to_list() == [first * 10**6, second * 10**6]
    rows = [
        _row(q, amount * 10**6, bsns_year=year, rcept_no=receipt, stock_code=proof["code"])
        for q, amount, receipt in zip((2, 3), (first, second), receipts, strict=True)
    ]
    for source in (rows, rows[::-1]):
        series, periods = buildTimeseriesFromFrame(pl.DataFrame(source), stockCode=proof["code"])
        values = series["CF"][_CF]
        assert values[periods.index(f"{year}-Q3")] == expected * 10**6
        trace = series.flowEvidence[f"{year}-Q3"][_CF]["operands"]
        assert [item["rceptNo"] for item in trace] == receipts[::-1]
        table = pl.DataFrame(
            {
                "항목": ["영업활동현금흐름"],
                "snakeId": [_CF],
                **{p.replace("-", ""): [v] for p, v in zip(periods, values, strict=True)},
            }
        )
        result = _summarizeStatement("CF", table, selectedPeriod=year + "Q3")
        assert result["currency"] == "KRW"
        assert result["rows"][0]["value"] == expected * 10**6


@pytest.mark.parametrize("case", _WEB["cases"], ids=lambda case: case["name"])
def testWebCashFlowContract(case):
    """현금흐름 상세표, 터미널, 기업 분기 재무표와 동일한 입력과 보류 기준을 사용한다."""
    rows = [
        {
            **_WEB["base"],
            **_WEB["quarters"][q - 1],
            "thstrm_amount": str(amount) if amount is not None else None,
            **(extra[0] if extra else {}),
        }
        for q, amount, *extra in case["rows"]
    ]
    frame = pl.DataFrame(rows)
    for source in (frame, frame.reverse()):
        series, periods = buildTimeseriesFromFrame(source)
        values = dict(zip(periods, series["CF"].get(_CF, [])))
        assert [values.get(f"2025-Q{q}") for q in range(1, 5)] == case["expected"]
        assert _CAPEX not in series["CF"]
        for quarter, expected in case.get("check", {}).items():
            if quarter == "prior":
                assert series.flowEvidence["2025-Q2"][_CF]["operands"][1]["rceptNo"] == expected
            else:
                assert series.flowEvidence[f"2025-Q{quarter}"][_CF]["reason"] == expected
